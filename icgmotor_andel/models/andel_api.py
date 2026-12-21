# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
"""Cliente de la API pública de Andel Automoción.

Todas las operaciones son un POST a una única URL con un JSON que lleva el
código de operación (``op``) y el usuario/contraseña de la tienda; el token
público va en la cabecera ``Authorization: Bearer``.
"""

import json
import logging
import re
import time
from datetime import datetime

import requests

from odoo import SUPERUSER_ID, api, fields, models
from odoo.exceptions import UserError
from odoo.modules import module as odoo_module

_logger = logging.getLogger(__name__)

OPERATIONS = {
    50: "GetArticleXId",
    51: "GetArticleXRefyProv",
    52: "GetArticleXRefyProvList",
    53: "GetArticlesXRef",
    54: "GetArticleXTecdoc",
    55: "GetMarcasYFamilias",
    60: "GetTarifas",
}

STOCK_FIELDS = (
    "andel_stock_sev",
    "andel_stock_mlg",
    "andel_stock_mad",
    "andel_stock_bcn",
    "andel_stock_total",
)

# Claves en las que Andel puede devolver el motivo de un success=false.
ERROR_KEYS = ("message", "mensaje", "error", "msg", "descripcion")


# Explicación de los estados HTTP más habituales al llamar a Andel.
HTTP_HINTS = {
    401: "Andel no ha aceptado el token público",
    403: "Andel no permite el acceso con este token o desde este servidor",
    404: "la dirección de la API no existe en el servidor de Andel; revisa la "
    "URL o consulta con el Dpto. Informático de Andel",
    500: "error interno en el servidor de Andel",
    502: "el servicio de Andel no está disponible",
    503: "el servicio de Andel no está disponible (caído o en mantenimiento)",
    504: "el servicio de Andel no ha respondido a tiempo",
}


def andel_error(message, transport=False):
    """``UserError`` de una llamada a Andel.

    Se usa ``UserError`` tal cual (no una subclase) para que el cliente web
    lo muestre como aviso y no como error con traza técnica.

    ``andel_transport=True``: no se ha obtenido respuesta válida (red, HTTP,
    JSON, credenciales sin configurar…), así que no tiene sentido hacer más
    llamadas. ``False``: Andel ha respondido ``success=false`` a esta
    petición concreta.
    """
    error = UserError(message)
    error.andel_transport = transport
    return error


def is_transport_error(error):
    return getattr(error, "andel_transport", True)


def to_float(value):
    """Número de Andel (a veces llega como texto, p. ej. "64.85") a float."""
    if value in (None, "", False):
        return 0.0
    if isinstance(value, str):
        value = value.strip().replace(",", ".")
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def to_int(value):
    return int(to_float(value))


def to_date(value):
    """Fecha de Andel ('20261101') a date; vacía o inválida → False."""
    value = str(value or "").strip()
    if len(value) != 8 or not value.isdigit():
        return False
    try:
        return datetime.strptime(value, "%Y%m%d").date()
    except ValueError:
        return False


# Máximo de parejas proveedor/referencia por llamada a la op 52.
MAX_LIST_ITEMS = 100


def parse_prov_ref_list(raw_text):
    """Texto con una línea "numProv;referencia" por artículo a ``[(num, ref)]``.

    Admite ';', ',', tabulador o espacio como separador.
    """
    items = []
    for number, raw in enumerate((raw_text or "").splitlines(), start=1):
        raw = raw.strip()
        if not raw:
            continue
        parts = re.split(r"[;,\t ]+", raw, maxsplit=1)
        if len(parts) != 2 or not parts[0].isdigit() or not parts[1].strip():
            raise UserError(
                f"Línea {number} de la lista no válida: '{raw}'. "
                "Formato: número de proveedor;referencia"
            )
        items.append((int(parts[0]), parts[1].strip()))
    if not items:
        raise UserError("La lista está vacía.")
    if len(items) > MAX_LIST_ITEMS:
        raise UserError(f"Como máximo {MAX_LIST_ITEMS} líneas por consulta.")
    return items


def text(value):
    return str(value if value is not None else "").strip()


class AndelApi(models.AbstractModel):
    _name = "andel.api"
    _description = "Cliente API Andel Automoción"

    # ------------------------------------------------------------------
    # Operaciones de artículos (op 50-54)
    # ------------------------------------------------------------------
    @api.model
    def andel_article_by_id(self, cod_interno):
        """op 50: artículo por código interno de Andel."""
        data = self._andel_call(50, {"codInterno": int(cod_interno)})
        return self._andel_parse_articles(data)

    @api.model
    def andel_articles_by_ref_prov(self, num_prov, refer):
        """op 51: artículo por número de proveedor en Andel + referencia."""
        data = self._andel_call(51, {"numProv": int(num_prov), "refer": refer})
        return self._andel_parse_articles(data)

    @api.model
    def andel_articles_by_ref_prov_list(self, items):
        """op 52: como la op 51 para una lista de ``(num_prov, refer)``."""
        lista = [{"numProv": int(num), "refer": ref} for num, ref in items]
        data = self._andel_call(52, {"lista": lista})
        return self._andel_parse_articles(data)

    @api.model
    def andel_articles_by_ref(self, refer):
        """op 53: artículos de cualquier marca con esa referencia."""
        data = self._andel_call(53, {"refer": refer})
        return self._andel_parse_articles(data)

    @api.model
    def andel_articles_by_tecdoc(self, num_prov, refer):
        """op 54: artículo por número de proveedor en TecDoc + referencia."""
        data = self._andel_call(54, {"numProv": int(num_prov), "refer": refer})
        return self._andel_parse_articles(data)

    # ------------------------------------------------------------------
    # Marcas y familias (op 55) y tarifas (op 60)
    # ------------------------------------------------------------------
    @api.model
    def andel_brands_families(self, marca="", fam1="", fam2=""):
        """op 55: marcas y familias/subfamilias (filtros opcionales)."""
        data = self._andel_call(
            55, {"marca": marca or "", "fam1": fam1 or "", "fam2": fam2 or ""}
        )
        return [
            {
                "marca": text(row.get("marca")),
                **{f"fam{n}": text(row.get(f"fam{n}")) for n in range(1, 5)},
                **{f"fam{n}_desc": text(row.get(f"fam{n}desc")) for n in range(1, 5)},
            }
            for row in data.get("marcasYFamilias") or []
            if isinstance(row, dict)
        ]

    @api.model
    def andel_tariffs(self):
        """op 60 ALL: cabeceras de todas las tarifas."""
        data = self._andel_call(60, {"idOp": "ALL", "valor": "", "lang": "es"})
        return [
            {
                "id_tarifa": to_int(row.get("idTarifa")),
                "descripcion": text(row.get("descripcion")),
                "fecha_vigor": to_date(row.get("fechaVigor")),
                "familia1": text(row.get("familia1")),
                "familia2": text(row.get("familia2")),
                "marca_isi": text(row.get("marcaIsi")),
            }
            for row in data.get("tarifaCab") or []
            if isinstance(row, dict)
        ]

    @api.model
    def andel_tariff_lines(self, id_tarifa):
        """op 60 DWN: líneas de una tarifa, sin convertir (pueden ser miles).

        Usar ``_andel_parse_tariff_line`` sólo con las que interesen.
        """
        data = self._andel_call(
            60, {"idOp": "DWN", "valor": str(int(id_tarifa)), "lang": "es"}
        )
        return [row for row in data.get("tarifaDet") or [] if isinstance(row, dict)]

    @api.model
    def _andel_parse_tariff_line(self, raw):
        price = to_float(raw.get("precioVigor"))
        discount = to_float(raw.get("dtoVigor"))
        return {
            "id_tarifa": to_int(raw.get("idTarifa")),
            "cod_interno": to_int(raw.get("codInterno")),
            "descripcion": text(raw.get("descripcion")),
            "ref_prov": text(raw.get("refProv")),
            "ref_andel": text(raw.get("refAndel")),
            "ean13": text(raw.get("ean13")),
            "marca": text(raw.get("marca")),
            **{f"familia{n}": text(raw.get(f"familia{n}")) for n in range(1, 5)},
            "estado": text(raw.get("estado")),
            "lote": to_float(raw.get("lote")),
            "litros_sigaus": to_float(raw.get("litrosSigaus")),
            "fecha_vigor": to_date(raw.get("fechaVigor")),
            "precio": price,
            "descuento": discount,
            "precio_neto": price * (1 - discount / 100.0),
            "precio_anterior": to_float(raw.get("precioAnterior")),
            "descuento_anterior": to_float(raw.get("dtoAnterior")),
            "ref_casco": text(raw.get("refCasco")),
            "neto_casco": to_float(raw.get("netoCasco")),
            "prov_pref": to_int(raw.get("provPref")),
            "sustituye_a": text(raw.get("sustituyeA")),
            "sustituido_por": text(raw.get("sustituidoPor")),
        }

    # ------------------------------------------------------------------
    # Transporte
    # ------------------------------------------------------------------
    @api.model
    def _andel_get_config(self):
        company = self.env.company.sudo()
        config = {
            "url": (company.andel_api_url or "").strip(),
            "token": (company.andel_api_token or "").strip(),
            "user": company.andel_api_user or "",
            "password": company.andel_api_password or "",
            "timeout": company.andel_api_timeout or 30,
        }
        labels = {
            "url": "URL",
            "token": "token público",
            "user": "usuario",
            "password": "contraseña",
        }
        missing = [label for key, label in labels.items() if not config[key]]
        if missing:
            raise andel_error(
                "Falta configurar la conexión con Andel ("
                + ", ".join(missing)
                + ") en Ajustes > Ajustes generales > Andel Automoción.",
                transport=True,
            )
        return config

    @api.model
    def _andel_call(self, op, params):
        """Llama a la operación ``op`` y devuelve el JSON de respuesta.

        Cada llamada queda en ``andel.api.log`` (con la contraseña oculta),
        también cuando falla.

        :raises UserError: (``andel_error``) si no hay respuesta válida o ``success`` es falso.
        """
        config = self._andel_get_config()
        operation = OPERATIONS.get(op, str(op))
        payload = {
            "op": op,
            "usuario": config["user"],
            "password": config["password"],
            **params,
        }
        headers = {
            "Authorization": f"Bearer {config['token']}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        status, text, data, error, transport = 0, "", None, None, False
        start = time.monotonic()
        try:
            response = requests.post(
                config["url"], json=payload, headers=headers, timeout=config["timeout"]
            )
            status, text = response.status_code, response.text
            if status >= 400:
                hint = HTTP_HINTS.get(status)
                error = f"Andel ha respondido HTTP {status}" + (f": {hint}" if hint else "")
                transport = True
            else:
                data = response.json()
                if not isinstance(data, dict):
                    error, transport = "Respuesta de Andel con formato inesperado", True
                elif not data.get("success"):
                    error = self._andel_error_message(data)
        except requests.Timeout:
            error = f"Andel no ha respondido en {config['timeout']} segundos"
            transport = True
        except requests.RequestException as exc:
            error, transport = f"No se ha podido conectar con Andel: {exc}", True
        except ValueError:
            error, transport = "La respuesta de Andel no es JSON válido", True
        duration_ms = int((time.monotonic() - start) * 1000)

        self._andel_log(
            {
                "company_id": self.env.company.id,
                "user_id": self.env.uid,
                "op": op,
                "operation": operation,
                "http_status": status,
                "success": not error,
                "error": error,
                "duration_ms": duration_ms,
                "request_body": json.dumps(
                    {**payload, "password": "***"}, ensure_ascii=False
                ),
                "response_body": text,
            }
        )
        if error:
            raise andel_error(f"Andel ({operation}): {error}", transport=transport)
        return data

    @api.model
    def _andel_error_message(self, data):
        for key in ERROR_KEYS:
            if isinstance(data.get(key), str) and data[key].strip():
                return data[key].strip()
        return "Andel ha devuelto success=false sin indicar el motivo"

    @api.model
    def _andel_log(self, vals):
        """Guarda el registro en una transacción propia: se conserva aunque la
        operación que hizo la llamada termine con error y se deshaga."""
        Log = self.env["andel.api.log"]
        vals["request_body"] = Log._truncate(vals["request_body"])
        vals["response_body"] = Log._truncate(vals["response_body"])
        if odoo_module.current_test:
            # En los tests todo va en la transacción del test (que se deshace).
            Log.sudo().create(vals)
            return
        try:
            with self.env.registry.cursor() as cr:
                api.Environment(cr, SUPERUSER_ID, {})["andel.api.log"].create(vals)
        except Exception:
            _logger.exception("No se ha podido guardar el registro de llamada a Andel")

    # ------------------------------------------------------------------
    # Respuesta
    # ------------------------------------------------------------------
    @api.model
    def _andel_parse_articles(self, data):
        articles = data.get("articulos")
        if articles is None:
            articles = data.get("articulo")
        if isinstance(articles, dict):
            articles = [articles]
        return [self._andel_parse_article(a) for a in articles or [] if a]

    @api.model
    def _andel_parse_article(self, raw):
        """Artículo "reducido" de Andel a un dict con nombres de Odoo."""
        stocks = {
            "stock_sev": to_float(raw.get("stkSEV")),
            "stock_mlg": to_float(raw.get("stkMLG")),
            "stock_mad": to_float(raw.get("stkMAD")),
            "stock_bcn": to_float(raw.get("stkBCN")),
        }
        price = to_float(raw.get("precioVigor"))
        discount = to_float(raw.get("dtoVigor"))
        return {
            "cod_interno": to_int(raw.get("codInterno")),
            "ref_prov": (raw.get("refProv") or "").strip(),
            "ref_andel": (raw.get("refAndel") or "").strip(),
            "descripcion": (raw.get("descripcion") or "").strip(),
            "marca": (raw.get("marca") or "").strip(),
            "prov_pref": to_int(raw.get("provPref")),
            **stocks,
            "stock_total": sum(stocks.values()),
            "precio": price,
            "descuento": discount,
            "precio_neto": price * (1 - discount / 100.0),
        }

    @api.model
    def _andel_find_products(self, cod_internos):
        """Productos de Odoo cuyo código interno de Andel está en la lista.

        En Odoo el código interno de Andel es la referencia interna del
        producto, normalmente con ceros a la izquierda (222 → '0000222').

        :returns: ``{cod_interno: product.template}``
        """
        codes = {c for c in cod_internos if c}
        if not codes:
            return {}
        candidates = set()
        for code in codes:
            candidates |= {str(code), str(code).zfill(7)}
        variants = self.env["product.product"].search(
            [("default_code", "in", list(candidates))]
        )
        result = {}
        for variant in variants:
            code = to_int(variant.default_code)
            if code in codes and code not in result:
                result[code] = variant.product_tmpl_id
        return result

    @api.model
    def _andel_store_articles(self, articles):
        """Guarda cada artículo como última consulta del producto de Odoo con
        su código interno.

        :returns: ``{cod_interno: product.template}`` de los encontrados.
        """
        products = self._andel_find_products([a["cod_interno"] for a in articles])
        for article in articles:
            product = products.get(article["cod_interno"])
            if product:
                product.sudo().write(self._andel_product_vals(article))
        return products

    @api.model
    def _andel_product_vals(self, article):
        """Valores a guardar en el producto con el resultado de la consulta."""
        vals = {
            "andel_fecha_consulta": fields.Datetime.now(),
            "andel_estado": "encontrado" if article else "no_encontrado",
            "andel_error": False,
        }
        if article:
            vals.update(
                {
                    "andel_ref_prov": article["ref_prov"],
                    "andel_ref_andel": article["ref_andel"],
                    "andel_descripcion": article["descripcion"],
                    "andel_marca": article["marca"],
                    "andel_prov_pref": article["prov_pref"],
                    "andel_stock_sev": article["stock_sev"],
                    "andel_stock_mlg": article["stock_mlg"],
                    "andel_stock_mad": article["stock_mad"],
                    "andel_stock_bcn": article["stock_bcn"],
                    "andel_stock_total": article["stock_total"],
                    "andel_precio": article["precio"],
                    "andel_descuento": article["descuento"],
                    "andel_precio_neto": article["precio_neto"],
                }
            )
        else:
            # Que no quede a la vista un stock antiguo de un artículo que
            # Andel ya no devuelve.
            vals.update(dict.fromkeys(STOCK_FIELDS, 0.0))
        return vals
