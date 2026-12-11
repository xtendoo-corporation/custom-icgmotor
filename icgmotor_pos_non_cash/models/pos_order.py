# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
from odoo import api, models

from odoo.addons.icgmotor_pos_order_api.models.pos_order import PAYMENT_KINDS

NON_CASH_KIND = "no_efectivo"


class PosOrder(models.Model):
    _inherit = "pos.order"

    @api.model
    def _icgmotor_payment_kind_names(self):
        return super()._icgmotor_payment_kind_names() + [NON_CASH_KIND]

    @api.model
    def _icgmotor_find_payment_method(self, methods, kind):
        key = kind.lower()
        if key == NON_CASH_KIND:
            return methods.filtered("icgmotor_non_cash")[:1]
        if key in PAYMENT_KINDS:
            # «tarjeta» (diario banco) no debe devolver el método «No efectivo»
            methods = methods.filtered(lambda m: not m.icgmotor_non_cash)
        return super()._icgmotor_find_payment_method(methods, kind)
