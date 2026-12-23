# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
from odoo import api, models
from odoo.tools import SQL

LIKE_OPERATORS = ("ilike", "like")
# Coincidencia parcial del código de barras solo con 8 caracteres o más: casi
# todos los EAN españoles empiezan por 8435, y "8435" devolvía ~190.000
# artículos (de 0,02 s a 10 s). El código completo se encuentra siempre.
MIN_BARCODE_CHARS = 8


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
        que usa el índice trigram de ``barcode``, solo a partir de
        ``MIN_BARCODE_CHARS`` caracteres.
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
