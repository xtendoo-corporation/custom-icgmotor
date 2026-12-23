# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
import math
from collections import defaultdict

from odoo import api, models
from odoo.exceptions import UserError
from odoo.tools import float_compare

from odoo.addons.icgmotor_api.tools import get_float

from .product_pricelist import ITEM_PRICE_LEVELS, LIST_PRICE_LEVEL


def parse_price_levels(item, levels):
    """Lee ``precio_N`` de ``item`` para los niveles indicados.

    :returns: ``{nivel: precio}`` solo con las claves presentes. En los
        precios 2 a 6, ``null`` o ``0`` significan "sin precio en esa tarifa"
        (``None``); el precio 1 (precio de venta) es obligatorio si se envía.
    """
    prices = {}
    for level in levels:
        key = f"precio_{level}"
        if key not in item:
            continue
        if item[key] is None and level != LIST_PRICE_LEVEL:
            prices[level] = None
            continue
        price = get_float(item, key)
        if not math.isfinite(price) or price < 0:
            raise UserError(f"El campo '{key}' debe ser un número mayor o igual que 0.")
        prices[level] = price if (price or level == LIST_PRICE_LEVEL) else None
    return prices


class ProductTemplate(models.Model):
    _inherit = "product.template"

    @api.model
    def _icgmotor_set_gestool_prices(self, prices_by_template):
        """Guarda los precios 1 a 6 de GESTOOL de varios artículos a la vez.

        :param prices_by_template: ``{template_id: {nivel: precio o None}}``
        :returns: ids de las plantillas con algún cambio.
        """
        pricelists = self.env["product.pricelist"]._icgmotor_price_pricelists()
        changed = set()

        # Precio 1 = precio de venta del artículo (escrituras agrupadas).
        list_prices = {
            template_id: levels[LIST_PRICE_LEVEL]
            for template_id, levels in prices_by_template.items()
            if LIST_PRICE_LEVEL in levels
        }
        if list_prices:
            to_write = defaultdict(list)
            templates = self.with_context(active_test=False).browse(list(list_prices))
            for template in templates:
                price = list_prices[template.id]
                if float_compare(template.list_price, price, precision_digits=6):
                    to_write[price].append(template.id)
            for price, template_ids in to_write.items():
                self.browse(template_ids).write({"list_price": price})
                changed.update(template_ids)

        changed |= self.env["product.pricelist.item"]._icgmotor_sync_prices(
            prices_by_template, pricelists
        )
        return changed

    def _icgmotor_gestool_prices(self):
        """``{template_id: {"precio_1": ..., ..., "precio_6": ...}}``

        Los precios 2 a 6 sin línea en su tarifa salen como ``None``.
        """
        pricelists = self.env["product.pricelist"]._icgmotor_price_pricelists()
        level_by_pricelist = {pricelists[level].id: level for level in ITEM_PRICE_LEVELS}
        result = {
            template.id: {
                "precio_1": template.list_price,
                **{f"precio_{level}": None for level in ITEM_PRICE_LEVELS},
            }
            for template in self
        }
        if self:
            items = self.env["product.pricelist.item"].search_fetch(
                [
                    ("icgmotor_gestool", "=", True),
                    ("pricelist_id", "in", list(level_by_pricelist)),
                    ("product_tmpl_id", "in", self.ids),
                ],
                ["pricelist_id", "product_tmpl_id", "fixed_price"],
            )
            for item in items:
                level = level_by_pricelist[item.pricelist_id.id]
                result[item.product_tmpl_id.id][f"precio_{level}"] = item.fixed_price
        return result

    # -------------------------------------------------------------------------
    # API de artículos: precios 2 a 6 en el mismo alta/modificación
    # -------------------------------------------------------------------------

    @api.model
    def _icgmotor_api_upsert(self, item):
        if "precio_1" in item:
            raise UserError(
                "En la API de artículos el precio 1 es 'precio_venta'; "
                "'precio_1' solo se usa en la API de tarifas (/prices)."
            )
        prices = parse_price_levels(item, ITEM_PRICE_LEVELS)
        product, outcome, *extra = super()._icgmotor_api_upsert(item)
        if prices and self._icgmotor_set_gestool_prices({product.id: prices}):
            if outcome == "sin_cambios":
                outcome = "actualizado"
        return product, outcome, *extra
