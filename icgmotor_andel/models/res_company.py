# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
from odoo import fields, models

ANDEL_DEFAULT_URL = "https://pedidos.andelautomocion.com/pedidosweb/api/andel"


class ResCompany(models.Model):
    _inherit = "res.company"

    andel_api_url = fields.Char(
        string="URL API Andel",
        default=ANDEL_DEFAULT_URL,
        groups="base.group_system",
    )
    andel_api_token = fields.Char(
        string="Token público Andel",
        groups="base.group_system",
        help="Token público que facilita el Dpto. Informático de Andel "
        "(cabecera Authorization: Bearer).",
    )
    andel_api_user = fields.Char(
        string="Usuario tienda Andel",
        groups="base.group_system",
    )
    andel_api_password = fields.Char(
        string="Contraseña tienda Andel",
        groups="base.group_system",
    )
    andel_api_timeout = fields.Integer(
        string="Tiempo de espera Andel (s)",
        default=30,
        groups="base.group_system",
    )
