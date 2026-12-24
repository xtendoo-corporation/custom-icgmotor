# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
from odoo import _, api, fields, models

# Precios de la ficha de artículo de GESTOOL (pVenta1 ... pVenta6)
PRICE_LEVELS = (1, 2, 3, 4, 5, 6)
# El precio 1 es el precio de venta del artículo (list_price): su tarifa no
# tiene líneas por artículo. Los precios 2 a 6 son líneas de precio fijo.
LIST_PRICE_LEVEL = 1
ITEM_PRICE_LEVELS = (2, 3, 4, 5, 6)


class ProductPricelist(models.Model):
    _inherit = "product.pricelist"

    icgmotor_price_level = fields.Integer(
        string="Precio de GESTOOL",
        copy=False,
        readonly=True,
        index="btree_not_null",
        help="Precio de la ficha de artículo de GESTOOL (1 a 6) que se carga "
        "en esta tarifa desde la API. El precio 1 es el precio de venta del "
        "artículo; los precios 2 a 6 son una línea de precio fijo por artículo.",
    )

    # 0 / NULL = tarifa sin precio de GESTOOL (Odoo guarda False como 0)
    _icgmotor_price_level_uniq = models.UniqueIndex(
        "(icgmotor_price_level) WHERE icgmotor_price_level > 0",
        "Ya hay otra tarifa para ese precio de GESTOOL.",
    )
    _icgmotor_price_level_range = models.Constraint(
        "CHECK(icgmotor_price_level IS NULL OR icgmotor_price_level BETWEEN 0 AND 6)",
        "El precio de GESTOOL debe estar entre 1 y 6.",
    )

    def _domain_item_ids(self):
        # Las líneas de GESTOOL (hasta 1,5 millones por tarifa) no caben en
        # pricelist.item_ids: la pestaña Reglas de la ficha trae al navegador
        # todos los ids del one2many (con 1,5 M la consulta pasa de 5 minutos)
        # y Odoo recorre item_ids al facturar cada línea de un ticket del TPV.
        # Todas las líneas de la tarifa se ven con el botón «Artículos»
        # (lista paginada). El cálculo de precios no usa item_ids.
        return [*super()._domain_item_ids(), ("icgmotor_gestool", "=", False)]

    @api.model
    def _icgmotor_price_pricelists(self):
        """Tarifas Precio 1 a Precio 6, creándolas si faltan.

        Si ya existe una tarifa con ese nombre sin precio asignado, se adopta
        (en vez de crear otra con el mismo nombre).

        :returns: ``{nivel: product.pricelist}``
        """
        Pricelist = self.sudo().with_context(active_test=False)
        found = {
            pricelist.icgmotor_price_level: pricelist
            for pricelist in Pricelist.search([("icgmotor_price_level", ">", 0)])
        }
        for level in PRICE_LEVELS:
            if level in found:
                continue
            name = f"Precio {level}"
            pricelist = Pricelist.search(
                [("name", "=", name), "|", ("icgmotor_price_level", "=", False), ("icgmotor_price_level", "=", 0)],
                order="active desc, id",
                limit=1,
            )
            if pricelist:
                pricelist.icgmotor_price_level = level
            else:
                pricelist = Pricelist.create(
                    {
                        "name": name,
                        "icgmotor_price_level": level,
                        # Detrás de la tarifa por defecto (secuencia 10)
                        "sequence": 10 + level,
                    }
                )
            found[level] = pricelist
        # Sin sudo para quien llama
        return {level: pricelist.with_env(self.env) for level, pricelist in found.items()}

    def action_icgmotor_open_items(self):
        """Todas las líneas de la tarifa (de GESTOOL y manuales), paginadas."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("%s: artículos", self.name),
            "res_model": "product.pricelist.item",
            "view_mode": "list,form",
            "views": [
                (self.env.ref("icgmotor_pricelist_api.product_pricelist_item_gestool_list").id, "list"),
                (False, "form"),
            ],
            "search_view_id": self.env.ref(
                "icgmotor_pricelist_api.product_pricelist_item_gestool_search"
            ).id,
            "domain": [("pricelist_id", "=", self.id)],
            "context": {"default_pricelist_id": self.id},
        }
