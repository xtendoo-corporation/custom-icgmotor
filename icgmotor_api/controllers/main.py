# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
"""Base de la API JSON de ICG Motor.

Todos los endpoints de los módulos ``icgmotor_*`` heredan de
:class:`IcgmotorApiMixin` y delegan en :meth:`IcgmotorApiMixin._api_call`,
que se encarga de:

* Autenticar el token (``Authorization: Bearer <token>`` o ``X-API-Token``).
* Ejecutar la petición como el usuario asociado al token (sin sudo).
* Parsear el cuerpo JSON.
* Devolver siempre una respuesta JSON homogénea::

      {"success": bool, "code": "CODIGO", "message": "texto", ...}

* Registrar la petición en ``icgmotor.api.log``.
"""

import json
import logging
import time

from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)

API_PREFIX = "/api/icgmotor/v1"


class ApiError(Exception):
    """Error controlado de la API: se devuelve tal cual al cliente."""

    def __init__(self, code, message, http_status=400, **extra):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status
        self.extra = extra

    def to_dict(self):
        return {
            "success": False,
            "code": self.code,
            "message": self.message,
            **self.extra,
        }


class IcgmotorApiMixin:
    """Infraestructura común para los controladores de la API."""

    # -------------------------------------------------------------------------

    def _api_call(self, handler, read_body=False):
        """Ejecuta ``handler(token, payload)`` con autenticación, log y errores.

        :param handler: callable que recibe ``(token, payload)`` y devuelve un
            dict (HTTP 200) o una tupla ``(dict, http_status)``.
        :param read_body: si ``True`` se exige y parsea un cuerpo JSON.
        """
        start = time.monotonic()
        httpreq = request.httprequest
        raw_body = httpreq.get_data(cache=True, as_text=True) if read_body else ""
        token = request.env["icgmotor.api.token"].sudo().browse()
        try:
            token = self._authenticate()
            user = token.user_id
            request.update_env(
                user=user.id,
                context=dict(
                    request.env.context,
                    lang=user.lang,
                    tz=user.tz,
                    allowed_company_ids=[user.company_id.id],
                ),
            )
            payload = self._parse_json(raw_body) if read_body else None
            result = handler(token, payload)
            data, status = result if isinstance(result, tuple) else (result, 200)
        except ApiError as e:
            data, status = e.to_dict(), e.http_status
        except Exception:
            request.env.cr.rollback()
            _logger.exception("ICG Motor API: error no controlado en %s", httpreq.path)
            data, status = (
                ApiError(
                    "INTERNAL_ERROR",
                    "Error interno del servidor. Consulta el registro de peticiones.",
                    500,
                ).to_dict(),
                500,
            )
        body = json.dumps(data, ensure_ascii=False, default=str)
        self._log_request(token, status, data, raw_body, body, start)
        return request.make_response(
            body,
            headers=[
                ("Content-Type", "application/json; charset=utf-8"),
                ("Cache-Control", "no-store"),
            ],
            status=status,
        )

    def _authenticate(self):
        headers = request.httprequest.headers
        raw_token = self._extract_bearer_token(headers.get("Authorization", ""))
        raw_token = raw_token or headers.get("X-API-Token", "").strip()
        if not raw_token:
            raise ApiError(
                "MISSING_TOKEN",
                "Se requiere autenticación. Incluye 'Authorization: Bearer <token>'.",
                401,
            )
        token = request.env["icgmotor.api.token"].sudo()._authenticate(raw_token)
        if not token:
            _logger.warning(
                "ICG Motor API: token inválido o inactivo desde %s",
                request.httprequest.remote_addr,
            )
            raise ApiError(
                "INVALID_TOKEN", "Token de autenticación inválido o inactivo.", 401
            )
        return token

    @staticmethod
    def _extract_bearer_token(auth_header):
        parts = (auth_header or "").strip().split(" ", 1)
        if len(parts) == 2 and parts[0].lower() == "bearer":
            return parts[1].strip()
        return ""

    @staticmethod
    def _parse_json(raw_body):
        if not raw_body:
            raise ApiError("EMPTY_BODY", "El cuerpo de la petición está vacío.")
        try:
            return json.loads(raw_body)
        except ValueError as e:
            raise ApiError("INVALID_JSON", f"JSON no válido: {e}") from e

    @staticmethod
    def _get_batch(payload, key, max_items):
        """Extrae y valida la lista ``payload[key]`` de una petición por lotes."""
        if not isinstance(payload, dict) or not isinstance(payload.get(key), list):
            raise ApiError(
                "INVALID_PAYLOAD",
                f"El cuerpo debe ser un objeto JSON con la lista '{key}'.",
            )
        items = payload[key]
        if not items:
            raise ApiError("INVALID_PAYLOAD", f"La lista '{key}' está vacía.")
        if len(items) > max_items:
            raise ApiError(
                "TOO_MANY_ITEMS",
                f"Máximo {max_items} elementos por petición ({len(items)} recibidos).",
            )
        return items

    @staticmethod
    def _get_pagination(default_limit=100, max_limit=1000):
        args = request.httprequest.args
        try:
            limit = int(args.get("limit", default_limit))
            offset = int(args.get("offset", 0))
        except ValueError as e:
            raise ApiError(
                "INVALID_PARAMETER", "'limit' y 'offset' deben ser enteros."
            ) from e
        if limit < 1 or offset < 0:
            raise ApiError("INVALID_PARAMETER", "'limit' u 'offset' fuera de rango.")
        return min(limit, max_limit), offset

    @staticmethod
    def _log_request(token, status, data, raw_body, response_body, start):
        httpreq = request.httprequest
        try:
            Log = request.env["icgmotor.api.log"].sudo()
            with request.env.cr.savepoint():
                Log.create(
                    {
                        "token_id": token.id or False,
                        "method": httpreq.method,
                        "endpoint": httpreq.full_path.rstrip("?"),
                        "http_status": status,
                        "code": data.get("code"),
                        "success": bool(data.get("success")),
                        "duration_ms": int((time.monotonic() - start) * 1000),
                        "remote_ip": httpreq.remote_addr,
                        "request_body": Log._truncate(raw_body),
                        "response_body": Log._truncate(response_body),
                    }
                )
        except Exception:
            _logger.exception("ICG Motor API: no se pudo registrar la petición")


class IcgmotorApiController(IcgmotorApiMixin, http.Controller):
    """Endpoints genéricos de la API."""

    # -------------------------------------------------------------------------
    # Endpoints
    # -------------------------------------------------------------------------

    @http.route(
        f"{API_PREFIX}/connection/test",
        type="http",
        auth="none",
        methods=["GET", "POST"],
        csrf=False,
        save_session=False,
        readonly=False,
    )
    def api_connection_test(self, **kwargs):
        """Comprueba conectividad y validez del token."""
        return self._api_call(self._handle_connection_test)

    def _handle_connection_test(self, token, payload):
        user = request.env.user
        return {
            "success": True,
            "code": "CONNECTION_OK",
            "message": "Conexión validada correctamente.",
            "token": token.name,
            "usuario": user.name,
            "compania": user.company_id.name,
            "base_de_datos": request.env.cr.dbname,
        }
