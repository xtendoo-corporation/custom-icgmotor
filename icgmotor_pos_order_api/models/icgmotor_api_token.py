# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
from odoo import _, fields, models
from odoo.exceptions import UserError


class IcgmotorApiToken(models.Model):
    _inherit = "icgmotor.api.token"

    # El TPV se configura en el usuario; aquí solo se muestra/edita por comodidad.
    pos_config_id = fields.Many2one(
        related="user_id.icgmotor_pos_config_id",
        readonly=False,
        string="Punto de venta",
    )

    def _icgmotor_get_pos_config(self):
        """TPV del usuario del token; si no tiene y solo hay uno, ese."""
        self.ensure_one()
        if self.user_id.icgmotor_pos_config_id:
            return self.user_id.icgmotor_pos_config_id
        configs = self.env["pos.config"].search([])
        if len(configs) == 1:
            return configs
        raise UserError(
            _(
                "Hay varios puntos de venta: indica en el usuario '%(user)s' "
                "en cuál se registran los pedidos de la API.",
                user=self.user_id.name,
            )
        )
