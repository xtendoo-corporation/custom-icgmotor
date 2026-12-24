# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
from collections import defaultdict

from odoo import api, fields, models
from odoo.tools import float_compare
from odoo.tools.sql import create_index

from .product_pricelist import ITEM_PRICE_LEVELS


class ProductPricelistItem(models.Model):
    _inherit = "product.pricelist.item"

    icgmotor_gestool = fields.Boolean(
        string="Precio de GESTOOL",
        readonly=True,
        copy=False,
        help="Línea creada por la API de tarifas: GESTOOL la sobrescribe en "
        "cada actualización de precios.",
    )

    def init(self):
        super().init()
        # Odoo busca las reglas de una tarifa con
        #   pricelist_id = X AND (product_tmpl_id IS NULL OR product_tmpl_id IN (...))
        # Con solo el índice de pricelist_id recorrería las ~1,5 M líneas de
        # la tarifa en cada cálculo de precio.
        create_index(
            self.env.cr,
            "product_pricelist_item_pricelist_tmpl_index",
            self._table,
            ["pricelist_id", "product_tmpl_id"],
        )
        # Una sola línea de GESTOOL por tarifa y artículo (también sirve para
        # buscar las líneas existentes de cada lote). Las condiciones de los
        # índices parciales son las mismas que escribe el ORM (IS TRUE / IS NOT
        # TRUE): si no, PostgreSQL no los usa.
        create_index(
            self.env.cr,
            "product_pricelist_item_icgmotor_gestool_uniq",
            self._table,
            ["pricelist_id", "product_tmpl_id"],
            unique=True,
            where="icgmotor_gestool IS TRUE",
        )
        # Botón «Artículos»: líneas de una tarifa de 80 en 80 (ORDER BY id DESC
        # LIMIT 80), todas o solo las de GESTOOL, sin ordenar 1,5 M de filas.
        # Sustituye al índice parcial de la 19.0.1.0.0 (solo GESTOOL).
        create_index(
            self.env.cr,
            "product_pricelist_item_pricelist_id_id_index",
            self._table,
            ["pricelist_id", "id"],
        )
        self.env.cr.execute("DROP INDEX IF EXISTS product_pricelist_item_icgmotor_gestool_list_index")
        # Pestaña Reglas de la ficha y pricelist.item_ids: solo las reglas que
        # no son de GESTOOL (misma condición que genera el ORM para el dominio).
        create_index(
            self.env.cr,
            "product_pricelist_item_icgmotor_manual_index",
            self._table,
            ["pricelist_id"],
            where="icgmotor_gestool IS NOT TRUE",
        )
        # GESTOOL actualiza precios a menudo: con huecos en cada página,
        # PostgreSQL reescribe la fila sin tocar los índices (HOT update).
        self.env.cr.execute(
            "SELECT reloptions FROM pg_class WHERE oid = %s::regclass", [self._table]
        )
        if "fillfactor=85" not in (self.env.cr.fetchone()[0] or []):
            self.env.cr.execute(f'ALTER TABLE "{self._table}" SET (fillfactor = 85)')

    @api.model
    def _icgmotor_sync_prices(self, prices_by_template, pricelists):
        """Crea, actualiza o borra las líneas de GESTOOL (precios 2 a 6).

        Trabaja por lotes: una consulta para las líneas existentes y un solo
        create/unlink, con las escrituras agrupadas por precio.

        :param prices_by_template: ``{template_id: {nivel: precio o None}}``.
            Solo se tocan los niveles presentes; ``None`` borra la línea (el
            artículo vuelve al precio de venta en esa tarifa).
        :param pricelists: ``{nivel: product.pricelist}``
        :returns: ids de las plantillas con algún cambio.
        """
        level_by_pricelist = {
            pricelists[level].id: level for level in ITEM_PRICE_LEVELS if level in pricelists
        }
        existing = {}
        if prices_by_template:
            items = self.search_fetch(
                [
                    ("icgmotor_gestool", "=", True),
                    ("pricelist_id", "in", list(level_by_pricelist)),
                    ("product_tmpl_id", "in", list(prices_by_template)),
                ],
                ["pricelist_id", "product_tmpl_id", "fixed_price"],
                order="id",
            )
            for item in items:
                key = (item.product_tmpl_id.id, level_by_pricelist[item.pricelist_id.id])
                existing[key] = item

        to_create = []
        to_unlink = self.browse()
        to_write = defaultdict(list)
        changed = set()
        for template_id, levels in prices_by_template.items():
            for level, price in levels.items():
                if level not in ITEM_PRICE_LEVELS:
                    continue
                item = existing.get((template_id, level))
                if not price:
                    if item:
                        to_unlink |= item
                        changed.add(template_id)
                elif not item:
                    to_create.append(
                        {
                            "pricelist_id": pricelists[level].id,
                            "product_tmpl_id": template_id,
                            "applied_on": "1_product",
                            "compute_price": "fixed",
                            "fixed_price": price,
                            "icgmotor_gestool": True,
                        }
                    )
                    changed.add(template_id)
                elif float_compare(item.fixed_price, price, precision_digits=6):
                    to_write[price].append(item.id)
                    changed.add(template_id)
        if to_unlink:
            to_unlink.unlink()
        for price, item_ids in to_write.items():
            self.browse(item_ids).write({"fixed_price": price})
        if to_create:
            self.create(to_create)
        return changed
