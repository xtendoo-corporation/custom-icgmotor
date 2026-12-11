# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
from odoo import models


class PosSession(models.Model):
    _inherit = "pos.session"

    def get_closing_control_data(self):
        """Marca en los datos de cierre los métodos «No efectivo».

        Se les pone ``type = "non_cash"`` (y la marca ``icgmotor_non_cash``)
        para que el popup de cierre no pida recuento ni calcule diferencias:
        se muestran aparte, solo con importe y nº de operaciones.
        """
        data = super().get_closing_control_data()
        non_cash_ids = set(
            self.config_id.payment_method_ids.filtered("icgmotor_non_cash").ids
        )
        for method in data.get("non_cash_payment_methods", []):
            if method["id"] in non_cash_ids:
                method["type"] = "non_cash"
                method["icgmotor_non_cash"] = True
        return data
