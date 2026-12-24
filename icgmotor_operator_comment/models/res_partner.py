# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
from odoo import models


class ResPartner(models.Model):
    _name = "res.partner"
    _inherit = ["res.partner", "icgmotor.operator.comment.mixin"]

    def _icgmotor_comment_records(self):
        # El comentario de la empresa también sale al elegir uno de sus contactos
        self.ensure_one()
        records = self
        if self.commercial_partner_id != self:
            records |= self.commercial_partner_id
        return records
