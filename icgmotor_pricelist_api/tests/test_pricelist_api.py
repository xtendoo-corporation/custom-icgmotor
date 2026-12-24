# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
import json

from odoo.tests import HttpCase, new_test_user, tagged

PREFIX = "/api/icgmotor/v1"


@tagged("post_install", "-at_install")
class TestPricelistApi(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = new_test_user(
            cls.env,
            login="icgmotor_pricelist_api_user",
            groups="base.group_user,stock.group_stock_manager,"
            "sales_team.group_sale_manager,product.group_product_manager",
        )
        cls.token = cls.env["icgmotor.api.token"].create(
            {"name": "Test tarifas", "user_id": cls.user.id}
        )
        cls.pricelists = cls.env["product.pricelist"]._icgmotor_price_pricelists()
        Template = cls.env["product.template"]
        cls.product_a = Template.create(
            {"name": "Pastillas freno", "default_code": "PRL-A", "list_price": 100.0}
        )
        cls.product_b = Template.create(
            {"name": "Filtro aceite", "default_code": "PRL-B", "list_price": 10.0}
        )

    def _call(self, method, path, payload=None, params=None):
        res = self.url_open(
            PREFIX + path,
            data=json.dumps(payload) if payload is not None else None,
            params=params,
            method=method,
            headers={
                "Authorization": f"Bearer {self.token.token}",
                "Content-Type": "application/json",
            },
        )
        return res.status_code, res.json()

    def _price(self, level, template):
        return self.pricelists[level]._get_product_price(template.product_variant_id, 1.0)

    def _items(self, template):
        return self.env["product.pricelist.item"].search(
            [("icgmotor_gestool", "=", True), ("product_tmpl_id", "=", template.id)]
        )

    def test_pricelists(self):
        self.assertEqual(sorted(self.pricelists), [1, 2, 3, 4, 5, 6])
        for level, pricelist in self.pricelists.items():
            self.assertEqual(pricelist.icgmotor_price_level, level)
        status, data = self._call("GET", "/pricelists")
        self.assertEqual(status, 200, data)
        self.assertEqual(
            [(t["precio"], t["nombre"], t["clave"]) for t in data["tarifas"]],
            [(n, self.pricelists[n].name, f"precio_{n}") for n in range(1, 7)],
        )
        # Idempotente, y adopta por nombre una tarifa que haya perdido el nivel
        precio_2 = self.pricelists[2]
        precio_2.sudo().icgmotor_price_level = False
        again = self.env["product.pricelist"]._icgmotor_price_pricelists()
        self.assertEqual(again[2], precio_2)
        self.assertEqual(again, self.pricelists)

    def test_prices_load_update_and_remove(self):
        status, data = self._call("POST", "/prices", {"precios": [
            {"referencia": "PRL-A", "precio_1": 120.5, "precio_2": 110, "precio_3": "99,90",
             "precio_4": 95, "precio_5": 90, "precio_6": 85},
            {"referencia": "PRL-B", "precio_2": 9.5},
        ]})
        self.assertEqual(status, 200, data)
        self.assertTrue(data["success"], data)
        self.assertEqual((data["actualizados"], data["sin_cambios"]), (2, 0), data)
        self.assertEqual(data["resultados"][0]["id"], self.product_a.id)
        a, b = self.product_a, self.product_b
        self.assertEqual(a.list_price, 120.5)
        self.assertEqual(len(self._items(a)), 5)
        self.assertEqual(
            [self._price(n, a) for n in range(1, 7)], [120.5, 110, 99.9, 95, 90, 85]
        )
        # B: solo precio 2; en las demás tarifas, su precio de venta
        self.assertEqual([self._price(n, b) for n in range(1, 7)], [10, 9.5, 10, 10, 10, 10])
        item = self._items(a)[:1]
        self.assertEqual((item.applied_on, item.compute_price), ("1_product", "fixed"))
        self.assertFalse(item.product_id)

        # Mismos precios: sin cambios
        status, data = self._call("POST", "/prices", {"precios": [
            {"referencia": "PRL-A", "precio_1": 120.5, "precio_2": 110, "precio_3": 99.9}]})
        self.assertEqual(data["resultados"][0]["resultado"], "sin_cambios", data)

        # Cambio de precio y borrado con null y con 0
        status, data = self._call("POST", "/prices", {"precios": [
            {"referencia": "PRL-A", "precio_3": 97, "precio_4": None, "precio_5": 0}]})
        self.assertEqual(data["resultados"][0]["resultado"], "actualizado", data)
        self.assertEqual(
            [self._price(n, a) for n in range(1, 7)], [120.5, 110, 97, 120.5, 120.5, 85]
        )
        self.assertEqual(len(self._items(a)), 3)

        # Borrar un precio que no existe no es un cambio
        status, data = self._call("POST", "/prices", {"precios": [
            {"referencia": "PRL-B", "precio_6": None}]})
        self.assertEqual(data["resultados"][0]["resultado"], "sin_cambios", data)

        # Las líneas de GESTOOL no se cargan en la pestaña Reglas de la tarifa,
        # sí en la del artículo y en el botón «Artículos» (junto a las manuales)
        pricelist = self.pricelists[2]
        manual = self.env["product.pricelist.item"].create(
            {"pricelist_id": pricelist.id, "compute_price": "percentage", "percent_price": 5}
        )
        self.assertFalse(pricelist.item_ids & self._items(a))
        self.assertIn(manual, pricelist.item_ids)
        self.assertEqual(a.pricelist_rule_ids & self._items(a), self._items(a))
        action = pricelist.action_icgmotor_open_items()
        listed = self.env["product.pricelist.item"].search(action["domain"])
        self.assertIn(manual, listed)
        self.assertTrue(self._items(a).filtered(lambda i: i.pricelist_id == pricelist) <= listed)
        self.assertEqual(listed.pricelist_id, pricelist)
        manual.unlink()

        # Consulta
        status, data = self._call("GET", "/prices", params={"referencia": "PRL-A"})
        self.assertEqual(status, 200, data)
        self.assertEqual(data["total"], 1)
        self.assertEqual(data["precios"][0], {
            "referencia": "PRL-A", "id": a.id, "precio_1": 120.5, "precio_2": 110.0,
            "precio_3": 97.0, "precio_4": None, "precio_5": None, "precio_6": 85.0,
        })

    def test_prices_errors_do_not_abort_batch(self):
        self.env["product.template"].create({"name": "Duplicado 1", "default_code": "PRL-DUP"})
        self.env["product.template"].create({"name": "Duplicado 2", "default_code": "PRL-DUP"})
        status, data = self._call("POST", "/prices", {"precios": [
            {"referencia": "PRL-A", "precio_2": 50},
            {"referencia": "NO-EXISTE", "precio_2": 1},
            {"referencia": "PRL-B", "precio_2": "abc"},
            {"referencia": "PRL-B", "precio_3": -1},
            {"referencia": "PRL-B", "precio_1": None},
            {"referencia": "PRL-B"},
            {"precio_2": 1},
            "texto",
            {"referencia": "PRL-A", "precio_3": 40},
            {"referencia": "PRL-DUP", "precio_2": 5},
        ]})
        self.assertEqual(status, 200, data)
        self.assertFalse(data["success"])
        self.assertEqual(data["code"], "BATCH_WITH_ERRORS")
        self.assertEqual((data["actualizados"], data["errores"]), (1, 9), data)
        results = data["resultados"]
        self.assertEqual(results[0]["resultado"], "actualizado")
        self.assertIn("No existe ningún artículo", results[1]["mensaje"])
        self.assertIn("numérico", results[2]["mensaje"])
        self.assertIn("mayor o igual que 0", results[3]["mensaje"])
        self.assertIn("precio_1", results[4]["mensaje"])
        self.assertIn("ningún precio", results[5]["mensaje"])
        self.assertIn("referencia", results[6]["mensaje"])
        self.assertIn("objeto JSON", results[7]["mensaje"])
        self.assertIn("ya viene en el elemento 0", results[8]["mensaje"])
        self.assertIn("varios artículos", results[9]["mensaje"])
        self.assertEqual(self._price(2, self.product_a), 50)
        self.assertEqual(self._price(3, self.product_a), 100)

        status, data = self._call("POST", "/prices", {"precios": []})
        self.assertEqual((status, data["code"]), (400, "INVALID_PAYLOAD"))

    def test_products_api_with_prices(self):
        status, data = self._call("POST", "/products", {"articulos": [
            {"referencia": "PRL-NEW", "nombre": "Nuevo con tarifas", "precio_venta": 50,
             "precio_2": 45, "precio_6": 30},
            {"referencia": "PRL-B", "precio_3": 8},
            {"referencia": "PRL-B", "precio_1": 8},
        ]})
        self.assertEqual(status, 200, data)
        results = data["resultados"]
        self.assertEqual(results[0]["resultado"], "creado", data)
        self.assertEqual(results[1]["resultado"], "actualizado", data)
        self.assertEqual(results[2]["resultado"], "error", data)
        self.assertIn("precio_venta", results[2]["mensaje"])
        new = self.env["product.template"].search([("default_code", "=", "PRL-NEW")])
        self.assertEqual([self._price(n, new) for n in range(1, 7)], [50, 45, 50, 50, 50, 30])
        self.assertEqual(self._price(3, self.product_b), 8)

        # Con una familia que no existe, el artículo y sus precios se guardan
        # sin familia
        status, data = self._call("POST", "/products", {"articulos": [
            {"referencia": "PRL-NOFAM", "nombre": "Sin familia", "familia": "NOEXISTE",
             "precio_venta": 20, "precio_4": 15}]})
        self.assertEqual(data["resultados"][0]["resultado"], "creado", data)
        self.assertTrue(data["resultados"][0]["avisos"], data)
        nofam = self.env["product.template"].search([("default_code", "=", "PRL-NOFAM")])
        self.assertFalse(nofam.categ_id)
        self.assertEqual([self._price(n, nofam) for n in range(1, 7)], [20, 20, 20, 15, 20, 20])
