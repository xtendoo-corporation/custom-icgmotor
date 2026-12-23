# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
"""Endpoints de artículos y familias para el programa externo.

GET  /api/icgmotor/v1/families   -> lista de familias
POST /api/icgmotor/v1/families   -> alta/modificación por lotes  {"familias": [...]}
GET  /api/icgmotor/v1/types      -> lista de tipos de artículo
POST /api/icgmotor/v1/types      -> alta/modificación por lotes  {"tipos": [...]}
GET  /api/icgmotor/v1/products   -> lista paginada de artículos
POST /api/icgmotor/v1/products   -> alta/modificación por lotes  {"articulos": [...]}

Ver README_API.md para el contrato completo.
"""

import logging

from odoo import fields, http
from odoo.exceptions import UserError
from odoo.http import request

from odoo.addons.icgmotor_api.controllers.main import (
    API_PREFIX,
    ApiError,
    IcgmotorApiMixin,
)

_logger = logging.getLogger(__name__)

MAX_BATCH_ITEMS = 500

_ROUTE_OPTS = {
    "type": "http",
    "auth": "none",
    "csrf": False,
    "save_session": False,
    # auth="none" es de solo lectura por defecto; siempre escribimos el log.
    "readonly": False,
}


class IcgmotorProductApiController(IcgmotorApiMixin, http.Controller):
    # -------------------------------------------------------------------------
    # Familias
    # -------------------------------------------------------------------------

    @http.route(f"{API_PREFIX}/families", methods=["GET"], **_ROUTE_OPTS)
    def api_families_get(self, **kwargs):
        return self._api_call(self._handle_families_get)

    @http.route(f"{API_PREFIX}/families", methods=["POST"], **_ROUTE_OPTS)
    def api_families_post(self, **kwargs):
        return self._api_call(self._handle_families_post, read_body=True)

    def _handle_families_get(self, token, payload):
        args = request.httprequest.args
        domain = []
        if args.get("codigo"):
            domain.append(("external_code", "=", args["codigo"]))
        families = request.env["product.category"].search(
            domain, order="complete_name, id"
        )
        return {
            "success": True,
            "code": "FAMILIES_OK",
            "message": "Familias obtenidas correctamente.",
            "total": len(families),
            "familias": [f._icgmotor_api_to_dict() for f in families],
        }

    def _handle_families_post(self, token, payload):
        items = self._get_batch(payload, "familias", MAX_BATCH_ITEMS)
        return self._process_batch(items, request.env["product.category"], "codigo")

    # -------------------------------------------------------------------------
    # Tipos de artículo
    # -------------------------------------------------------------------------

    @http.route(f"{API_PREFIX}/types", methods=["GET"], **_ROUTE_OPTS)
    def api_types_get(self, **kwargs):
        return self._api_call(self._handle_types_get)

    @http.route(f"{API_PREFIX}/types", methods=["POST"], **_ROUTE_OPTS)
    def api_types_post(self, **kwargs):
        return self._api_call(self._handle_types_post, read_body=True)

    def _handle_types_get(self, token, payload):
        args = request.httprequest.args
        domain = [("external_code", "!=", False)]
        if args.get("codigo"):
            domain = [("external_code", "=", args["codigo"])]
        types = request.env["product.tag"].search(domain, order="name, id")
        return {
            "success": True,
            "code": "TYPES_OK",
            "message": "Tipos de artículo obtenidos correctamente.",
            "total": len(types),
            "tipos": [t._icgmotor_api_to_dict() for t in types],
        }

    def _handle_types_post(self, token, payload):
        items = self._get_batch(payload, "tipos", MAX_BATCH_ITEMS)
        return self._process_batch(items, request.env["product.tag"], "codigo")

    # -------------------------------------------------------------------------
    # Artículos
    # -------------------------------------------------------------------------

    @http.route(f"{API_PREFIX}/products", methods=["GET"], **_ROUTE_OPTS)
    def api_products_get(self, **kwargs):
        return self._api_call(self._handle_products_get)

    @http.route(f"{API_PREFIX}/products", methods=["POST"], **_ROUTE_OPTS)
    def api_products_post(self, **kwargs):
        return self._api_call(self._handle_products_post, read_body=True)

    def _handle_products_get(self, token, payload):
        args = request.httprequest.args
        limit, offset = self._get_pagination()
        domain = []
        if args.get("referencia"):
            domain.append(("default_code", "=", args["referencia"]))
        if args.get("familia"):
            domain.append(("categ_id.external_code", "=", args["familia"]))
        if args.get("modificado_desde"):
            try:
                since = fields.Datetime.to_datetime(args["modificado_desde"])
            except ValueError as e:
                raise ApiError(
                    "INVALID_PARAMETER",
                    "'modificado_desde' debe tener formato 'AAAA-MM-DD HH:MM:SS' (UTC).",
                ) from e
            domain.append(("write_date", ">=", since))
        Product = request.env["product.template"]
        if args.get("incluir_archivados") in ("1", "true"):
            Product = Product.with_context(active_test=False)
        total = Product.search_count(domain)
        products = Product.search(domain, order="default_code, id", limit=limit, offset=offset)
        return {
            "success": True,
            "code": "PRODUCTS_OK",
            "message": "Artículos obtenidos correctamente.",
            "total": total,
            "limit": limit,
            "offset": offset,
            "articulos": [p._icgmotor_api_to_dict() for p in products],
        }

    def _handle_products_post(self, token, payload):
        items = self._get_batch(payload, "articulos", MAX_BATCH_ITEMS)
        return self._process_batch(
            items, request.env["product.template"], "referencia"
        )

    # -------------------------------------------------------------------------
    # Lotes
    # -------------------------------------------------------------------------

    def _process_batch(self, items, model, key_name):
        """Procesa cada elemento en su propio savepoint.

        Un elemento con error no impide que se guarden los demás.

        Sin chatter: con más de 1,5 millones de artículos, el mensaje
        "Producto creado" y el seguidor de cada plantilla y variante ocupaban
        la mitad de la base de datos y ralentizaban cada lote.
        """
        model = model.with_context(
            tracking_disable=True,
            mail_create_nolog=True,
            mail_create_nosubscribe=True,
            mail_notrack=True,
        )
        results = []
        counters = {
            "creado": 0,
            "actualizado": 0,
            "sin_cambios": 0,
            "error": 0,
            "avisos": 0,
        }
        for index, item in enumerate(items):
            key = item.get(key_name) if isinstance(item, dict) else None
            result = {"indice": index, key_name: key}
            try:
                if not isinstance(item, dict):
                    raise UserError("Cada elemento debe ser un objeto JSON.")
                with request.env.cr.savepoint():
                    record, outcome, *extra = model._icgmotor_api_upsert(item)
                result.update(resultado=outcome, id=record.id)
                warnings = extra[0] if extra else []
                if warnings:
                    result["avisos"] = warnings
                    counters["avisos"] += 1
            except UserError as e:
                # Incluye ValidationError y AccessError
                outcome = "error"
                result.update(resultado=outcome, mensaje=str(e.args[0]))
            except Exception as e:
                outcome = "error"
                _logger.exception(
                    "ICG Motor API: error procesando %s %s", model._name, key
                )
                result.update(resultado=outcome, mensaje=f"Error inesperado: {e}")
            counters[outcome] += 1
            results.append(result)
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
            "creados": counters["creado"],
            "actualizados": counters["actualizado"],
            "sin_cambios": counters["sin_cambios"],
            "errores": errors,
            "con_avisos": counters["avisos"],
            "resultados": results,
        }
