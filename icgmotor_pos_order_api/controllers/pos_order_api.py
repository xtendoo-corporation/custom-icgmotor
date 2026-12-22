# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
"""Endpoints de pedidos de TPV para el programa externo.

GET  /api/icgmotor/v1/pos/session        -> estado de la sesión 000 del TPV
POST /api/icgmotor/v1/pos/orders         -> registrar tickets  {"pedidos": [...]}
GET  /api/icgmotor/v1/pos/orders         -> consultar tickets registrados
POST /api/icgmotor/v1/pos/orders/status  -> qué referencias existen {"referencias": [...]}

Ver README_API.md para el contrato completo.
"""

import logging
from datetime import datetime, time, timedelta

import pytz
from psycopg2 import IntegrityError

from odoo import fields, http
from odoo.exceptions import UserError
from odoo.http import request

from odoo.addons.icgmotor_api.controllers.main import (
    API_PREFIX,
    ApiError,
    IcgmotorApiMixin,
)

_logger = logging.getLogger(__name__)

MAX_ORDERS = 50
MAX_STATUS_REFS = 500

_ROUTE_OPTS = {
    "type": "http",
    "auth": "none",
    "csrf": False,
    "save_session": False,
    "readonly": False,
}


class IcgmotorPosOrderApiController(IcgmotorApiMixin, http.Controller):
    # -------------------------------------------------------------------------
    # Sesión
    # -------------------------------------------------------------------------

    @http.route(f"{API_PREFIX}/pos/session", methods=["GET"], **_ROUTE_OPTS)
    def api_pos_session(self, **kwargs):
        return self._api_call(self._handle_session)

    def _handle_session(self, token, payload):
        name = request.httprequest.args.get("punto_venta")
        try:
            config = (
                request.env["pos.config"]._icgmotor_find_by_name(name)
                if name
                else self._get_pos_config(token)
            )
        except UserError as e:
            raise ApiError("POS_NOT_FOUND", str(e.args[0]), 404) from e
        session = request.env["pos.session"]._icgmotor_find_gestool_session(config)
        orders = session.order_ids
        return {
            "success": True,
            "code": "SESSION_OPEN" if session else "SESSION_NOT_CREATED",
            "message": (
                "Sesión 000 abierta."
                if session
                else "Aún no hay sesión 000: se creará con el primer ticket."
            ),
            "punto_venta": config.name,
            "sesion_abierta": bool(session),
            "sesion": session.name or None,
            "abierta_desde": fields.Datetime.to_string(session.start_at) if session else None,
            "tickets": len(orders),
            "importe_total": sum(orders.mapped("amount_total")),
        }

    # -------------------------------------------------------------------------
    # Alta de pedidos
    # -------------------------------------------------------------------------

    @http.route(f"{API_PREFIX}/pos/orders", methods=["POST"], **_ROUTE_OPTS)
    def api_pos_orders_post(self, **kwargs):
        return self._api_call(self._handle_orders_post, read_body=True)

    def _handle_orders_post(self, token, payload):
        items = self._get_batch(payload, "pedidos", MAX_ORDERS)
        Order = request.env["pos.order"]
        sessions = {}  # nombre de TPV enviado (o None) -> sesión 000
        results = []
        counters = {"creado": 0, "duplicado": 0, "error": 0, "avisos": 0}
        for index, item in enumerate(items):
            ref = item.get("referencia_externa") if isinstance(item, dict) else None
            result = {"indice": index, "referencia_externa": ref}
            try:
                if not isinstance(item, dict):
                    raise UserError("Cada pedido debe ser un objeto JSON.")
                session = self._get_gestool_session(token, item, sessions)
                result.update(punto_venta=session.config_id.name, sesion=session.name)
                with request.env.cr.savepoint():
                    order, outcome, warnings = Order._icgmotor_api_create(item, session)
                result.update(
                    resultado=outcome,
                    id=order.id,
                    pedido=order.name,
                    factura=order.account_move.name or None,
                    total=order.amount_total,
                )
                if warnings:
                    result["avisos"] = warnings
                    counters["avisos"] += 1
            except IntegrityError:
                # Otra petición ha registrado la misma referencia a la vez.
                order = Order.search([("icgmotor_external_ref", "=", ref)], limit=1)
                if not order:
                    raise
                outcome = "duplicado"
                result.update(resultado=outcome, id=order.id, pedido=order.name)
            except UserError as e:
                outcome = "error"
                result.update(resultado=outcome, mensaje=str(e.args[0]))
            except Exception as e:
                outcome = "error"
                _logger.exception("ICG Motor API: error registrando el pedido %s", ref)
                result.update(resultado=outcome, mensaje=f"Error inesperado: {e}")
            counters[outcome] += 1
            results.append(result)
        errors = counters["error"]
        return {
            "success": not errors,
            "code": "BATCH_OK" if not errors else "BATCH_WITH_ERRORS",
            "message": (
                "Todos los pedidos se han procesado correctamente."
                if not errors
                else f"{errors} de {len(items)} pedidos con error."
            ),
            "total": len(items),
            "creados": counters["creado"],
            "duplicados": counters["duplicado"],
            "errores": errors,
            "con_avisos": counters["avisos"],
            "resultados": results,
        }

    # -------------------------------------------------------------------------
    # Consulta
    # -------------------------------------------------------------------------

    @http.route(f"{API_PREFIX}/pos/orders", methods=["GET"], **_ROUTE_OPTS)
    def api_pos_orders_get(self, **kwargs):
        return self._api_call(self._handle_orders_get)

    def _handle_orders_get(self, token, payload):
        args = request.httprequest.args
        limit, offset = self._get_pagination()
        domain = [("icgmotor_external_ref", "!=", False)]
        if args.get("referencia_externa"):
            domain = [("icgmotor_external_ref", "=", args["referencia_externa"])]
        if args.get("fecha"):
            domain += self._day_domain(args["fecha"])
        if args.get("punto_venta"):
            try:
                config = request.env["pos.config"]._icgmotor_find_by_name(args["punto_venta"])
            except UserError as e:
                raise ApiError("POS_NOT_FOUND", str(e.args[0]), 404) from e
            domain.append(("config_id", "=", config.id))
        Order = request.env["pos.order"]
        total = Order.search_count(domain)
        orders = Order.search(domain, order="date_order, id", limit=limit, offset=offset)
        return {
            "success": True,
            "code": "ORDERS_OK",
            "message": "Pedidos obtenidos correctamente.",
            "total": total,
            "limit": limit,
            "offset": offset,
            "importe_total": sum(Order.search(domain).mapped("amount_total")),
            "pedidos": [o._icgmotor_api_to_dict() for o in orders],
        }

    @http.route(f"{API_PREFIX}/pos/orders/status", methods=["POST"], **_ROUTE_OPTS)
    def api_pos_orders_status(self, **kwargs):
        return self._api_call(self._handle_orders_status, read_body=True)

    def _handle_orders_status(self, token, payload):
        refs = self._get_batch(payload, "referencias", MAX_STATUS_REFS)
        refs = [str(r).strip() for r in refs if r not in (None, "")]
        orders = request.env["pos.order"].search([("icgmotor_external_ref", "in", refs)])
        found = {o.icgmotor_external_ref: o for o in orders}
        return {
            "success": True,
            "code": "STATUS_OK",
            "message": f"{len(found)} de {len(refs)} referencias registradas en Odoo.",
            "encontrados": [found[r]._icgmotor_api_to_dict() for r in refs if r in found],
            "no_encontrados": [r for r in refs if r not in found],
        }

    # -------------------------------------------------------------------------
    # Utilidades
    # -------------------------------------------------------------------------

    @staticmethod
    def _get_pos_config(token):
        # El token solo es legible por administradores: se resuelve en sudo y
        # el TPV se devuelve con el entorno (permisos) del usuario de la API.
        try:
            return token.sudo()._icgmotor_get_pos_config().with_env(request.env)
        except UserError as e:
            raise ApiError("POS_NOT_CONFIGURED", str(e.args[0]), 400) from e

    @staticmethod
    def _get_gestool_session(token, item, cache):
        """Sesión 000 del TPV del ticket (``punto_venta``), creándola si hace falta.

        Sin ``punto_venta`` se usa el TPV del usuario del token. Los errores
        se lanzan como ``UserError`` para que solo fallen los tickets afectados.
        """
        name = item.get("punto_venta")
        name = str(name).strip() if name not in (None, "") else None
        key = name.casefold() if name else None
        if key not in cache:
            if name:
                config = request.env["pos.config"]._icgmotor_find_by_name(name)
            else:
                config = token.sudo()._icgmotor_get_pos_config().with_env(request.env)
            # Savepoint propio: si falla, no arrastra al resto del lote, y si
            # luego falla el ticket la sesión creada se conserva.
            with request.env.cr.savepoint():
                cache[key] = request.env["pos.session"]._icgmotor_get_gestool_session(config)
        return cache[key]

    @staticmethod
    def _day_domain(value):
        """Dominio de ``date_order`` para un día local (``AAAA-MM-DD``)."""
        try:
            day = datetime.strptime(value.strip(), "%Y-%m-%d").date()
        except ValueError as e:
            raise ApiError("INVALID_PARAMETER", "'fecha' debe tener formato 'AAAA-MM-DD'.") from e
        tz = pytz.timezone(request.env.user.tz or "Europe/Madrid")
        start = tz.localize(datetime.combine(day, time.min)).astimezone(pytz.utc)
        end = start + timedelta(days=1)
        return [
            ("date_order", ">=", start.replace(tzinfo=None)),
            ("date_order", "<", end.replace(tzinfo=None)),
        ]
