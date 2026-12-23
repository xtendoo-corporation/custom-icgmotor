# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
"""Endpoints de tarifas (Precio 1 a Precio 6) para GESTOOL.

GET  /api/icgmotor/v1/pricelists -> las 6 tarifas y su precio de GESTOOL
GET  /api/icgmotor/v1/prices     -> precios 1 a 6 de los artículos (paginado)
POST /api/icgmotor/v1/prices     -> carga/actualización por lotes  {"precios": [...]}

Ver README_API.md para el contrato completo.
"""

from collections import defaultdict

from odoo import http
from odoo.exceptions import UserError
from odoo.http import request

from odoo.addons.icgmotor_api.controllers.main import API_PREFIX, IcgmotorApiMixin
from odoo.addons.icgmotor_api.tools import get_str

from ..models.product_pricelist import PRICE_LEVELS
from ..models.product_template import parse_price_levels

# Cada lote se procesa en bloque (pocas consultas por lote, no por artículo).
MAX_BATCH_ITEMS = 1000

NO_CHATTER = {
    "tracking_disable": True,
    "mail_create_nolog": True,
    "mail_create_nosubscribe": True,
    "mail_notrack": True,
}

_ROUTE_OPTS = {
    "type": "http",
    "auth": "none",
    "csrf": False,
    "save_session": False,
    # auth="none" es de solo lectura por defecto; siempre escribimos el log.
    "readonly": False,
}


class IcgmotorPricelistApiController(IcgmotorApiMixin, http.Controller):
    @http.route(f"{API_PREFIX}/pricelists", methods=["GET"], **_ROUTE_OPTS)
    def api_pricelists_get(self, **kwargs):
        return self._api_call(self._handle_pricelists_get)

    @http.route(f"{API_PREFIX}/prices", methods=["GET"], **_ROUTE_OPTS)
    def api_prices_get(self, **kwargs):
        return self._api_call(self._handle_prices_get)

    @http.route(f"{API_PREFIX}/prices", methods=["POST"], **_ROUTE_OPTS)
    def api_prices_post(self, **kwargs):
        return self._api_call(self._handle_prices_post, read_body=True)

    # -------------------------------------------------------------------------

    def _handle_pricelists_get(self, token, payload):
        pricelists = request.env["product.pricelist"]._icgmotor_price_pricelists()
        return {
            "success": True,
            "code": "PRICELISTS_OK",
            "message": "Tarifas obtenidas correctamente.",
            "tarifas": [
                {
                    "precio": level,
                    "clave": f"precio_{level}",
                    "id": pricelists[level].id,
                    "nombre": pricelists[level].name,
                    "activa": pricelists[level].active,
                }
                for level in PRICE_LEVELS
            ],
        }

    def _handle_prices_get(self, token, payload):
        args = request.httprequest.args
        limit, offset = self._get_pagination()
        domain = []
        if args.get("referencia"):
            domain.append(("default_code", "=", args["referencia"]))
        Template = request.env["product.template"].with_context(active_test=False)
        total = Template.search_count(domain)
        templates = Template.search_fetch(
            domain, ["default_code", "list_price"], order="default_code, id", limit=limit, offset=offset
        )
        prices = templates._icgmotor_gestool_prices()
        return {
            "success": True,
            "code": "PRICES_OK",
            "message": "Precios obtenidos correctamente.",
            "total": total,
            "limit": limit,
            "offset": offset,
            "precios": [
                {"referencia": t.default_code, "id": t.id, **prices[t.id]} for t in templates
            ],
        }

    def _handle_prices_post(self, token, payload):
        items = self._get_batch(payload, "precios", MAX_BATCH_ITEMS)
        env = request.env(context=dict(request.env.context, **NO_CHATTER))

        # 1. Validación de cada elemento (sin tocar la base de datos)
        results = []
        valid = {}  # índice -> (referencia, precios)
        seen = {}
        for index, item in enumerate(items):
            reference = item.get("referencia") if isinstance(item, dict) else None
            result = {"indice": index, "referencia": reference}
            results.append(result)
            try:
                if not isinstance(item, dict):
                    raise UserError("Cada elemento debe ser un objeto JSON.")
                reference = get_str(item, "referencia", required=True)
                result["referencia"] = reference
                prices = parse_price_levels(item, PRICE_LEVELS)
                if not prices:
                    raise UserError(
                        "No se ha enviado ningún precio (precio_1 a precio_6)."
                    )
                if reference in seen:
                    raise UserError(
                        f"La referencia '{reference}' ya viene en el elemento {seen[reference]} del lote."
                    )
                seen[reference] = index
                valid[index] = (reference, prices)
            except UserError as e:
                result.update(resultado="error", mensaje=str(e.args[0]))

        # 2. Artículos por referencia (una consulta para todo el lote)
        Template = env["product.template"].with_context(active_test=False)
        by_reference = defaultdict(list)
        if valid:
            for template in Template.search_fetch(
                [("default_code", "in", [ref for ref, _prices in valid.values()])],
                ["default_code"],
            ):
                by_reference[template.default_code].append(template.id)
        to_save = {}
        for index, (reference, prices) in valid.items():
            template_ids = by_reference.get(reference, [])
            if len(template_ids) == 1:
                to_save[index] = (template_ids[0], prices)
                continue
            message = (
                f"No existe ningún artículo con la referencia '{reference}': "
                "dalo de alta antes con la API de artículos."
                if not template_ids
                else f"Hay varios artículos con la referencia '{reference}' en Odoo. "
                "Corrígelo manualmente antes de sincronizar."
            )
            results[index].update(resultado="error", mensaje=message)

        # 3. Guardado en bloque
        changed = Template._icgmotor_set_gestool_prices(
            {template_id: prices for template_id, prices in to_save.values()}
        )
        counters = {"actualizado": 0, "sin_cambios": 0, "error": 0}
        for index, result in enumerate(results):
            if index in to_save:
                template_id = to_save[index][0]
                result.update(
                    resultado="actualizado" if template_id in changed else "sin_cambios",
                    id=template_id,
                )
            counters[result["resultado"]] += 1
        errors = counters["error"]
        return {
            "success": not errors,
            "code": "BATCH_OK" if not errors else "BATCH_WITH_ERRORS",
            "message": (
                "Todos los elementos se han procesado correctamente."
                if not errors
                else f"{errors} de {len(items)} elementos con error."
            ),
            "total": len(items),
            "actualizados": counters["actualizado"],
            "sin_cambios": counters["sin_cambios"],
            "errores": errors,
            "resultados": results,
        }
