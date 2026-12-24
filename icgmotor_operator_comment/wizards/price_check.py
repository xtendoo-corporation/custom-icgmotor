# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
from odoo import api, models


class IcgmotorPriceCheck(models.TransientModel):
    _inherit = "icgmotor.price.check"

    @api.onchange("partner_id")
    def _onchange_partner_id_icgmotor_comment(self):
        return self.partner_id._icgmotor_comment_warning() if self.partner_id else None

    @api.onchange("product_tmpl_id")
    def _onchange_product_tmpl_id_icgmotor_comment(self):
        return self.product_tmpl_id._icgmotor_comment_warning() if self.product_tmpl_id else None
