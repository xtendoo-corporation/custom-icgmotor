# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
from odoo import fields, models

# Referencia de ejemplo del manual de Andel: solo sirve para comprobar que
# las credenciales son válidas (la respuesta puede venir vacía).
TEST_REFERENCE = "ANF0001"


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    andel_api_url = fields.Char(related="company_id.andel_api_url", readonly=False)
    andel_api_token = fields.Char(related="company_id.andel_api_token", readonly=False)
    andel_api_user = fields.Char(related="company_id.andel_api_user", readonly=False)
    andel_api_password = fields.Char(
        related="company_id.andel_api_password", readonly=False
    )
    andel_api_timeout = fields.Integer(
        related="company_id.andel_api_timeout", readonly=False
    )

    def action_andel_test_connection(self):
        """Guarda los ajustes y hace una consulta de prueba (op 53)."""
        self.execute()
        articles = self.env["andel.api"].andel_articles_by_ref(TEST_REFERENCE)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": "Conexión con Andel correcta",
                "message": (
                    f"Andel ha aceptado las credenciales (consulta de prueba "
                    f"'{TEST_REFERENCE}': {len(articles)} artículo(s))."
                ),
                "type": "success",
                "sticky": False,
            },
        }
