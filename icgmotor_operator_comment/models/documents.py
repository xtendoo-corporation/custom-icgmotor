# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
"""Ventana del comentario al elegir cliente/proveedor o artículo."""
from odoo import api, models


def _partner_warning(partner):
    return partner._icgmotor_comment_warning() if partner else None


def _product_warning(product):
    return product._icgmotor_comment_warning() if product else None


class PosOrder(models.Model):
    _inherit = "pos.order"

    @api.onchange("partner_id")
    def _onchange_partner_id_icgmotor_comment(self):
        return _partner_warning(self.partner_id)


class PosOrderLine(models.Model):
    _inherit = "pos.order.line"

    @api.onchange("product_id")
    def _onchange_product_id_icgmotor_comment(self):
        return _product_warning(self.product_id)


class SaleOrder(models.Model):
    _inherit = "sale.order"

    @api.onchange("partner_id")
    def _onchange_partner_id_icgmotor_comment(self):
        return _partner_warning(self.partner_id)


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    @api.onchange("product_id")
    def _onchange_product_id_icgmotor_comment(self):
        return _product_warning(self.product_id)


class PurchaseOrder(models.Model):
    _inherit = "purchase.order"

    @api.onchange("partner_id")
    def _onchange_partner_id_icgmotor_comment(self):
        return _partner_warning(self.partner_id)


class PurchaseOrderLine(models.Model):
    _inherit = "purchase.order.line"

    @api.onchange("product_id")
    def _onchange_product_id_icgmotor_comment(self):
        return _product_warning(self.product_id)


class AccountMove(models.Model):
    _inherit = "account.move"

    @api.onchange("partner_id")
    def _onchange_partner_id_icgmotor_comment(self):
        return _partner_warning(self.partner_id)


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    @api.onchange("product_id")
    def _onchange_product_id_icgmotor_comment(self):
        return _product_warning(self.product_id)


class StockPicking(models.Model):
    _inherit = "stock.picking"

    @api.onchange("partner_id")
    def _onchange_partner_id_icgmotor_comment(self):
        return _partner_warning(self.partner_id)


class StockMove(models.Model):
    _inherit = "stock.move"

    @api.onchange("product_id")
    def _onchange_product_id_icgmotor_comment(self):
        return _product_warning(self.product_id)
