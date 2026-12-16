# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
"""Registro de las llamadas hechas a la API de Andel (soporte y auditoría)."""

from datetime import timedelta

from odoo import api, fields, models

BODY_MAX_LENGTH = 20000
DEFAULT_RETENTION_DAYS = 30


class AndelApiLog(models.Model):
    _name = "andel.api.log"
    _description = "Registro de llamadas a la API de Andel"
    _order = "id desc"
    _rec_name = "operation"

    company_id = fields.Many2one("res.company", string="Compañía", index=True)
    user_id = fields.Many2one("res.users", string="Usuario")
    op = fields.Integer(string="Op")
    operation = fields.Char(string="Operación")
    http_status = fields.Integer(string="Estado HTTP")
    success = fields.Boolean(string="Correcta")
    error = fields.Char()
    duration_ms = fields.Integer(string="Duración (ms)")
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

        Parámetro de sistema ``icgmotor_andel.log_retention_days`` (por defecto 30).
        """
        days = int(
            self.env["ir.config_parameter"]
            .sudo()
            .get_param("icgmotor_andel.log_retention_days", DEFAULT_RETENTION_DAYS)
        )
        limit_date = fields.Datetime.now() - timedelta(days=days)
        self.sudo().search([("create_date", "<", limit_date)]).unlink()
