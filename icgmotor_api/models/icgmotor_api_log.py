# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
"""Registro de las peticiones recibidas por la API (para soporte y auditoría)."""

from datetime import timedelta

from odoo import api, fields, models

# Tamaño máximo (caracteres) que se guarda de cada cuerpo de petición/respuesta.
BODY_MAX_LENGTH = 20000
DEFAULT_RETENTION_DAYS = 30


class IcgmotorApiLog(models.Model):
    _name = "icgmotor.api.log"
    _description = "Registro de Peticiones API - ICG Motor"
    _order = "id desc"
    _rec_name = "endpoint"

    token_id = fields.Many2one(
        comodel_name="icgmotor.api.token",
        string="Token",
        index=True,
        ondelete="set null",
    )
    method = fields.Char(string="Método")
    endpoint = fields.Char()
    http_status = fields.Integer(string="Estado HTTP")
    code = fields.Char(string="Código")
    success = fields.Boolean(string="Correcta")
    duration_ms = fields.Integer(string="Duración (ms)")
    remote_ip = fields.Char(string="IP remota")
    request_body = fields.Text(string="Petición")
    response_body = fields.Text(string="Respuesta")

    @api.model
    def _truncate(self, text):
        text = text or ""
        if len(text) > BODY_MAX_LENGTH:
            return text[:BODY_MAX_LENGTH] + "\n…[truncado]"
        return text

    @api.model
    def _gc_old_logs(self):
        """Cron: borra los registros más antiguos que el periodo de retención.

        Parámetro de sistema ``icgmotor_api.log_retention_days`` (por defecto 30).
        """
        days = int(
            self.env["ir.config_parameter"]
            .sudo()
            .get_param("icgmotor_api.log_retention_days", DEFAULT_RETENTION_DAYS)
        )
        limit_date = fields.Datetime.now() - timedelta(days=days)
        self.sudo().search([("create_date", "<", limit_date)]).unlink()
