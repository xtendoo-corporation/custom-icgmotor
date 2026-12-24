# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
from odoo import models


class ProductTemplate(models.Model):
    _name = "product.template"
    _inherit = ["product.template", "icgmotor.operator.comment.mixin"]


class ProductProduct(models.Model):
    _inherit = "product.product"

    # icgmotor_comment / icgmotor_show_comment llegan de la plantilla (_inherits)
    def _icgmotor_comment_warning(self):
        return self.product_tmpl_id._icgmotor_comment_warning()
