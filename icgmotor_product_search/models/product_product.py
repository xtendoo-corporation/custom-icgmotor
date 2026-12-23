# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
from odoo import api, models
from odoo.tools import SQL

LIKE_OPERATORS = ("ilike", "like")
# Por debajo de 3 caracteres el índice trigram no sirve y buscar el código de
# barras "contiene" recorrería toda la tabla.
MIN_BARCODE_CHARS = 3


class ProductProduct(models.Model):
    _inherit = "product.product"

    @api.model
    def _search_display_name(self, operator, value):
        """Añade la coincidencia parcial del código de barras.

        Odoo busca el producto por nombre, referencia o código de barras
        EXACTO, con una UNION de consultas que usan índices. La barra de
        búsqueda estándar de productos también encontraba códigos de barras
        parciales ('8435...'), pero con un OR que recorre toda la tabla. Para
        no perder esa coincidencia se añade a la UNION otra consulta más,
        que usa el índice trigram de ``barcode``.
        """
        domain = super()._search_display_name(operator, value)
        if (
            operator in LIKE_OPERATORS
            and isinstance(value, str)
            and len(value.strip()) >= MIN_BARCODE_CHARS
            and len(domain) == 1
            and tuple(domain[0][:2]) == ("id", "in")
            and isinstance(domain[0][2], SQL)
        ):
            barcode_query = self.with_context(active_test=False)._search(
                [("barcode", operator, value)]
            )
            domain = [
                (
                    "id",
                    "in",
                    SQL("(%s UNION ALL (%s))", domain[0][2], barcode_query.select()),
                )
            ]
        return domain
