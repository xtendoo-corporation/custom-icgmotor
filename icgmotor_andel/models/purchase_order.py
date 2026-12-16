# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
from odoo import fields, models
from odoo.exceptions import UserError


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    def action_andel_check(self):
        """Consulta en Andel el stock y precio de los productos del pedido."""
        products = self.order_line.product_id.product_tmpl_id
        if not products:
            raise UserError("El pedido no tiene productos que consultar.")
        return products.action_andel_check()


class PurchaseOrderLine(models.Model):
    _inherit = "purchase.order.line"

    andel_stock_total = fields.Float(related="product_id.andel_stock_total")
    andel_precio_neto = fields.Float(related="product_id.andel_precio_neto")
    andel_fecha_consulta = fields.Datetime(related="product_id.andel_fecha_consulta")
