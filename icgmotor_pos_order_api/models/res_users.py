# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
from odoo import fields, models


class ResUsers(models.Model):
    _inherit = "res.users"

    icgmotor_pos_config_id = fields.Many2one(
        comodel_name="pos.config",
        string="Punto de venta API (GESTOOL)",
        help=(
            "TPV en el que se registran (en su sesión 000) los tickets que "
            "llegan por la API con un token de este usuario sin indicar "
            "'punto_venta'."
        ),
    )
