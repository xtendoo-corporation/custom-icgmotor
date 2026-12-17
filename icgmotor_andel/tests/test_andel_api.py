# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
import json
from unittest.mock import patch

import requests

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, new_test_user, tagged

POST = "odoo.addons.icgmotor_andel.models.andel_api.requests.post"

ARTICLE = {
    "refProv": "WL7296",
    "refAndel": "ANF0001",
    "codInterno": 483669,
    "descripcion": "ANF0001 ANDEL FILTRO ACEITE",
    "marca": "ANDEL",
    "provPref": 225,
    "stkSEV": 1094,
    "stkMLG": 1230,
    "stkMAD": 1338,
    "stkBCN": 185,
    "precioVigor": 10.0,
    "dtoVigor": "40,5",
}


class FakeResponse:
    def __init__(self, data, status=200):
        self.status_code = status
        self.text = data if isinstance(data, str) else json.dumps(data)

    def json(self):
        return json.loads(self.text)


def ok(*articles):
    return FakeResponse({"success": True, "articulos": list(articles)})


@tagged("post_install", "-at_install")
class TestAndelApi(TransactionCase):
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
            cls.env,
            login="andel_purchase_user",
            groups="base.group_user,purchase.group_purchase_user",
        )
        cls.product = cls.env["product.template"].create(
            {"name": "Filtro aceite", "default_code": "0483669"}
        )
        cls.product_text = cls.env["product.template"].create(
            {"name": "Sin código Andel", "default_code": "TIPS"}
        )
        cls.Log = cls.env["andel.api.log"]

    def test_cod_interno_from_reference(self):
        self.assertEqual(self.product.andel_cod_interno, 483669)
        self.assertEqual(self.product_text.andel_cod_interno, 0)

    def test_check_product_stores_stock_and_price(self):
        product = self.product.with_user(self.user)
        with patch(POST, return_value=ok(ARTICLE)) as post:
            action = product.action_andel_check()
        args, kwargs = post.call_args
        self.assertEqual(args[0], "https://andel.test/api")
        self.assertEqual(
            kwargs["json"],
            {"op": 50, "usuario": "tienda", "password": "secreta", "codInterno": 483669},
        )
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer TOKEN")
        self.assertEqual(action["params"]["type"], "success")
        self.assertRecordValues(
            self.product,
            [
                {
                    "andel_estado": "encontrado",
                    "andel_ref_andel": "ANF0001",
                    "andel_ref_prov": "WL7296",
                    "andel_marca": "ANDEL",
                    "andel_prov_pref": 225,
                    "andel_stock_sev": 1094,
                    "andel_stock_bcn": 185,
                    "andel_stock_total": 3847,
                    "andel_precio": 10.0,
                    "andel_descuento": 40.5,
                    "andel_precio_neto": 5.95,
                }
            ],
        )
        log = self.Log.search([], limit=1)
        self.assertTrue(log.success)
        self.assertEqual(log.op, 50)
        self.assertNotIn("secreta", log.request_body)
        self.assertIn('"password": "***"', log.request_body)

    def test_not_found_resets_stock(self):
        self.product.sudo().write({"andel_stock_total": 50, "andel_stock_sev": 50})
        with patch(POST, return_value=ok()):
            self.product.action_andel_check()
        self.assertEqual(self.product.andel_estado, "no_encontrado")
        self.assertEqual(self.product.andel_stock_total, 0)
        self.assertEqual(self.product.andel_stock_sev, 0)

    def test_success_false_marks_error_and_logs(self):
        response = FakeResponse({"success": False, "mensaje": "Usuario no válido"})
        with patch(POST, return_value=response):
            action = (self.product | self.product_text).action_andel_check()
        self.assertEqual(self.product.andel_estado, "error")
        self.assertIn("Usuario no válido", self.product.andel_error)
        self.assertEqual(action["params"]["type"], "warning")
        self.assertIn("1 sin código interno", action["params"]["message"])
        log = self.Log.search([], limit=1)
        self.assertFalse(log.success)
        self.assertEqual(log.error, "Usuario no válido")

    def _check_error(self, side_effect, expected):
        # Sin assertRaises: deshace hasta un savepoint y perdería el registro.
        with patch(POST, side_effect=side_effect):
            try:
                self.product.action_andel_check()
            except UserError as exc:
                self.assertIn(expected, exc.args[0])
                # UserError exacto: el cliente web lo muestra como aviso, una
                # subclase saldría como error con traza técnica.
                self.assertIs(type(exc), UserError)
            else:
                self.fail("Se esperaba un error de conexión con Andel")

    def test_transport_errors(self):
        self._check_error(requests.Timeout(), "no ha respondido en 30")
        self._check_error(
            [FakeResponse("<html>502</html>", status=502)], "HTTP 502"
        )
        self._check_error(requests.ConnectionError("refused"), "No se ha podido conectar")
        self._check_error(
            [FakeResponse("<html>404</html>", status=404)],
            "HTTP 404: la dirección de la API no existe",
        )
        logs = self.Log.search([("success", "=", False)])
        self.assertEqual(len(logs), 4)
        self.assertEqual(logs[0].http_status, 404)
        self.assertEqual(logs[2].http_status, 502)

    def test_transport_error_after_some_products_keeps_results(self):
        product2 = self.product.copy({"default_code": "0000222"})
        responses = [ok(ARTICLE), requests.Timeout()]
        with patch(POST, side_effect=responses):
            action = (self.product | product2).action_andel_check()
        self.assertEqual(self.product.andel_estado, "encontrado")
        self.assertFalse(product2.andel_estado)
        self.assertIn("interrumpida", action["params"]["message"])
        self.assertTrue(action["params"]["sticky"])

    def test_missing_configuration(self):
        self.env.company.andel_api_token = False
        with self.assertRaisesRegex(UserError, "token público"):
            self.env["andel.api"].andel_articles_by_ref("X")

    def test_search_by_reference_matches_products(self):
        other = dict(ARTICLE, codInterno=999, refAndel="OTRO", marca="MANN")
        wizard = self.env["andel.article.search"].with_user(self.user).create(
            {"search_type": "referencia", "referencia": " WL7296 "}
        )
        with patch(POST, return_value=ok(ARTICLE, other)) as post:
            wizard.action_search()
        self.assertEqual(post.call_args.kwargs["json"]["op"], 53)
        self.assertEqual(post.call_args.kwargs["json"]["refer"], "WL7296")
        self.assertEqual(len(wizard.line_ids), 2)
        line = wizard.line_ids.filtered(lambda l: l.cod_interno == 483669)
        self.assertEqual(line.product_tmpl_id, self.product)
        self.assertFalse(wizard.line_ids.filtered(lambda l: l.cod_interno == 999).product_tmpl_id)
        self.assertEqual(self.product.andel_estado, "encontrado")
        self.assertEqual(wizard.result_message, "2 artículo(s) en Andel, 1 en Odoo.")

    def test_search_provider_tecdoc_and_list(self):
        Wizard = self.env["andel.article.search"]
        cases = [
            ({"search_type": "proveedor_andel", "num_prov": 1, "referencia": "AI20020"},
             {"op": 51, "numProv": 1, "refer": "AI20020"}),
            ({"search_type": "tecdoc", "num_prov": 38, "referencia": "LS867B"},
             {"op": 54, "numProv": 38, "refer": "LS867B"}),
            ({"search_type": "cod_interno", "cod_interno": 483669},
             {"op": 50, "codInterno": 483669}),
            ({"search_type": "lista", "lista": "418;LS867B\n\n29 09241\n"},
             {"op": 52, "lista": [{"numProv": 418, "refer": "LS867B"},
                                  {"numProv": 29, "refer": "09241"}]}),
        ]
        for vals, expected in cases:
            wizard = Wizard.create(vals)
            with patch(POST, return_value=ok(ARTICLE)) as post:
                wizard.action_search()
            sent = post.call_args.kwargs["json"]
            for key, value in expected.items():
                self.assertEqual(sent[key], value, vals["search_type"])
        with self.assertRaisesRegex(UserError, "Línea 1"):
            Wizard.create({"search_type": "lista", "lista": "LS867B"}).action_search()

    def test_purchase_order_check(self):
        partner = self.env["res.partner"].create({"name": "Andel"})
        order = self.env["purchase.order"].create(
            {
                "partner_id": partner.id,
                "order_line": [
                    (0, 0, {"product_id": self.product.product_variant_id.id, "product_qty": 2})
                ],
            }
        )
        with patch(POST, return_value=ok(ARTICLE)):
            order.with_user(self.user).action_andel_check()
        self.assertEqual(order.order_line.andel_stock_total, 3847)
        self.assertAlmostEqual(order.order_line.andel_precio_neto, 5.95)
