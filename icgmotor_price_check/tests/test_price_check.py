# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
import json
from unittest.mock import patch

import requests
from lxml import etree

from odoo.tests import TransactionCase, new_test_user, tagged

POST = "odoo.addons.icgmotor_andel.models.andel_api.requests.post"


class FakeResponse:
    def __init__(self, data, status=200):
        self.status_code = status
        self.text = json.dumps(data)

    def json(self):
        return json.loads(self.text)


def andel_article(code, sev, mad):
    return FakeResponse(
        {
            "success": True,
            "articulos": [
                {"codInterno": code, "refAndel": f"R{code}", "marca": "MARCA", "provPref": 1,
                 "stkSEV": sev, "stkMLG": 1, "stkMAD": mad, "stkBCN": 0,
                 "precioVigor": 0, "dtoVigor": 0}
            ],
        }
    )


@tagged("post_install", "-at_install")
class TestPriceCheck(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.write(
            {
                "andel_api_url": "https://andel.test/api",
                "andel_api_token": "TOKEN",
                "andel_api_user": "tienda",
                "andel_api_password": "secreta",
            }
        )
        cls.user = new_test_user(
            cls.env, login="price_check_user", groups="base.group_user,stock.group_stock_user"
        )
        Product = cls.env["product.template"]
        cls.main = Product.create(
            {"name": "Pastilla Andel", "default_code": "0003362", "list_price": 100.0,
             "is_storable": True}
        )
        cls.cross_a = Product.create(
            {"name": "Pastilla TRW", "default_code": "0064919", "list_price": 80.0}
        )
        cls.cross_b = Product.create(
            {"name": "Pastilla sin código", "default_code": "TRW-X", "list_price": 50.0}
        )
        cls.main.optional_product_ids = cls.cross_a
        cls.main.pos_optional_product_ids = cls.cross_a | cls.cross_b
        Pricelist = cls.env["product.pricelist"]
        Pricelist.search([]).write({"sequence": 100})
        cls.talleres = Pricelist.create(
            {
                "name": "Talleres test",
                "sequence": 1,
                "item_ids": [
                    (0, 0, {"applied_on": "3_global", "compute_price": "percentage",
                            "percent_price": 10}),
                ],
            }
        )
        cls.especial = Pricelist.create(
            {
                "name": "Especial test",
                "sequence": 2,
                "item_ids": [
                    (0, 0, {"applied_on": "1_product", "product_tmpl_id": cls.main.id,
                            "compute_price": "fixed", "fixed_price": 70.0}),
                ],
            }
        )
        cls.partner = cls.env["res.partner"].create(
            {"name": "Taller cliente", "property_product_pricelist": cls.talleres.id}
        )
        cls.env["stock.quant"]._update_available_quantity(
            cls.main.product_variant_id, cls.env.ref("stock.stock_location_stock"), 4
        )

    def _run(self, side_effect):
        wizard = self.env["icgmotor.price.check"].with_user(self.user).create(
            {"partner_id": self.partner.id, "product_tmpl_id": self.main.id}
        )
        with patch(POST, side_effect=side_effect) as post:
            wizard.action_run()
        return wizard, post

    def test_prices_crosses_and_stock(self):
        wizard, post = self._run([andel_article(3362, 10, 5), andel_article(64919, 0, 7)])
        # Solo se consulta en Andel lo que tiene referencia numérica.
        self.assertEqual([c.kwargs["json"]["codInterno"] for c in post.call_args_list],
                         [3362, 64919])
        self.assertEqual(wizard.pricelist_id, self.talleres)
        self.assertFalse(wizard.andel_message.startswith("No se ha podido"))
        self.assertEqual(wizard.cruces, 2)
        main, cross_a, cross_b = wizard.line_ids
        self.assertRecordValues(
            main,
            [{"es_principal": True, "default_code": "0003362", "list_price": 100.0,
              "precio_cliente": 90.0, "precio_1": 90.0, "precio_2": 70.0,
              "qty_available": 4.0, "free_qty": 4.0,
              "andel_stock_sev": 10, "andel_stock_mad": 5, "andel_stock_total": 16}],
        )
        self.assertRecordValues(
            cross_a,
            [{"es_principal": False, "default_code": "0064919", "list_price": 80.0,
              "precio_cliente": 72.0, "precio_1": 72.0, "precio_2": 80.0,
              "andel_stock_mad": 7, "andel_stock_total": 8}],
        )
        self.assertRecordValues(
            cross_b,
            [{"es_principal": False, "default_code": "TRW-X", "list_price": 50.0,
              "precio_cliente": 45.0, "andel_stock_total": 0}],
        )
        self.assertEqual(wizard.main_precio_cliente, 90.0)
        self.assertEqual(wizard.main_andel_stock_total, 16)
        prices = wizard.price_ids.filtered(lambda p: p.product_tmpl_id == self.main)
        self.assertEqual(
            prices.filtered("es_tarifa_cliente").mapped("precio"), [90.0]
        )
        self.assertIn(self.especial, prices.pricelist_id)

    def test_andel_down_still_shows_prices(self):
        wizard, _post = self._run(requests.Timeout())
        self.assertIn("No se ha podido consultar Andel", wizard.andel_message)
        self.assertEqual(len(wizard.line_ids), 3)
        self.assertEqual(wizard.main_precio_cliente, 90.0)

    def test_pricelist_columns_take_pricelist_names(self):
        Wizard = self.env["icgmotor.price.check"]
        arch = etree.fromstring(Wizard.get_views([(False, "form")])["views"]["form"]["arch"])
        columns = arch.xpath("//field[@name='line_ids']//field[starts-with(@name, 'precio_')]")
        labels = {c.get("name"): c.get("string") for c in columns}
        self.assertEqual(labels["precio_1"], "Talleres test")
        self.assertEqual(labels["precio_2"], "Especial test")
        count = len(Wizard._price_check_pricelists())
        if count < 8:
            hidden = arch.xpath("//field[@name='line_ids']//field[@name='precio_8']")[0]
            self.assertEqual(hidden.get("column_invisible"), "1")
        # Renombrar una tarifa cambia la cabecera (la vista no queda en caché).
        self.talleres.name = "Talleres renombrada"
        arch = Wizard.get_views([(False, "form")])["views"]["form"]["arch"]
        self.assertIn("Talleres renombrada", arch)
