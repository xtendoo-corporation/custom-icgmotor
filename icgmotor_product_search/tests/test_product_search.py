# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
from lxml import etree

from odoo.tests import TransactionCase, tagged

STANDARD_TEMPLATE_DOMAIN = [
    "|", "|", "|",
    ("default_code", "ilike", None),
    ("product_variant_ids.default_code", "ilike", None),
    ("name", "ilike", None),
    ("barcode", "ilike", None),
]
STANDARD_PRODUCT_DOMAIN = [
    "|", "|",
    ("default_code", "ilike", None),
    ("name", "ilike", None),
    ("barcode", "ilike", None),
]


def with_value(domain, value):
    return [
        (leaf[0], leaf[1], value) if isinstance(leaf, tuple) else leaf
        for leaf in domain
    ]


@tagged("post_install", "-at_install")
class TestProductSearch(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Template = cls.env["product.template"]
        cls.brake = Template.create({
            "name": "Pastillas de freno ICGTEST delanteras",
            "default_code": "ICGTST-FR-001",
            "barcode": "8435999000017",
        })
        cls.filter = Template.create({
            "name": "Filtro de aceite ICGTEST",
            "default_code": "ICGTST-FA-002",
            "barcode": "8435999000024",
        })
        cls.other = Template.create({
            "name": "Escobilla limpiaparabrisas",
            "default_code": "OTRO-003",
            "barcode": "7700000000031",
        })
        cls.all = cls.brake | cls.filter | cls.other

    def _search_view_domain(self, model, view_xmlid):
        arch = self.env[model].get_view(
            self.env.ref(view_xmlid).id, view_type="search"
        )["arch"]
        field = etree.fromstring(arch).xpath("//field[@name='name']")[0]
        return field.get("filter_domain")

    def test_views_use_display_name(self):
        for model, view in (
            ("product.template", "product.product_template_search_view"),
            ("product.product", "product.product_search_form_view"),
            ("product.product", "product.product_view_search_catalog"),
        ):
            self.assertEqual(
                self._search_view_domain(model, view),
                "[('display_name', 'ilike', self)]",
                view,
            )

    def test_template_same_results_as_standard(self):
        Template = self.env["product.template"]
        for term in ("ICGTEST", "freno", "ICGTST-FA", "fa-002", "84359990",
                     "8435999000017", "limpiaparabrisas", "no-existe-xyz"):
            standard = Template.search(
                with_value(STANDARD_TEMPLATE_DOMAIN, term)
                + [("id", "in", self.all.ids)]
            )
            new = Template.search(
                [("display_name", "ilike", term), ("id", "in", self.all.ids)]
            )
            self.assertEqual(new, standard, term)

    def test_product_same_results_as_standard(self):
        Product = self.env["product.product"]
        variants = self.all.product_variant_ids
        for term in ("ICGTEST", "freno", "ICGTST-FR", "84359990", "00000031",
                     "no-existe-xyz"):
            standard = Product.search(
                with_value(STANDARD_PRODUCT_DOMAIN, term)
                + [("id", "in", variants.ids)]
            )
            new = Product.search(
                [("display_name", "ilike", term), ("id", "in", variants.ids)]
            )
            self.assertEqual(new, standard, term)

    def test_partial_barcode(self):
        Product = self.env["product.product"]
        found = Product.search([("display_name", "ilike", "8435999000")])
        self.assertIn(self.brake.product_variant_id, found)
        self.assertIn(self.filter.product_variant_id, found)
        self.assertNotIn(self.other.product_variant_id, found)

    def test_short_value_skips_partial_barcode(self):
        # Menos de 8 caracteres: sin coincidencia parcial de código de barras
        # (un prefijo como 8435 casa con casi todo el catálogo).
        found = self.env["product.product"].search(
            [("display_name", "ilike", "8435999"),
             ("id", "in", self.all.product_variant_ids.ids)]
        )
        self.assertFalse(found)

    def test_negative_operator_untouched(self):
        Product = self.env["product.product"]
        found = Product.search(
            [("display_name", "not ilike", "ICGTEST"),
             ("id", "in", self.all.product_variant_ids.ids)]
        )
        self.assertEqual(found, self.other.product_variant_id)

    def test_name_search_partial_barcode(self):
        names = dict(
            self.env["product.product"].name_search("8435999000024", limit=5)
        )
        self.assertIn(self.filter.product_variant_id.id, names)
