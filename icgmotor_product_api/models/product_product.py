# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
from odoo import models

from .product_template import PRODUCT_SEARCH_INDEXES, create_search_indexes


class ProductProduct(models.Model):
    _inherit = "product.product"

    def init(self):
        super().init()
        create_search_indexes(self.env, self._table, PRODUCT_SEARCH_INDEXES)
