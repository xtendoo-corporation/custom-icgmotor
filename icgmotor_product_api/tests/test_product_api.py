# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
import json

from odoo.tests import HttpCase, new_test_user, tagged

PREFIX = "/api/icgmotor/v1"


@tagged("post_install", "-at_install")
class TestProductApi(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = new_test_user(
            cls.env,
            login="icgmotor_product_api_user",
            groups="base.group_user,stock.group_stock_manager,"
            "sales_team.group_sale_manager,product.group_product_manager",
        )
        cls.token = cls.env["icgmotor.api.token"].create(
            {"name": "Test", "user_id": cls.user.id}
        )
        Tax = cls.env["account.tax"]
        common = {
            "type_tax_use": "sale",
            "amount_type": "percent",
            "amount": 17.5,
            "company_id": cls.user.company_id.id,
        }
        cls.tax_goods = Tax.create({**common, "name": "T17.5 B", "tax_scope": "consu"})
        cls.tax_service = Tax.create(
            {**common, "name": "T17.5 S", "tax_scope": "service"}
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

    def _family(self, code):
        return self.env["product.category"].search([("external_code", "=", code)])

    def _product(self, reference):
        return (
            self.env["product.template"]
            .with_context(active_test=False)
            .search([("default_code", "=", reference)])
        )

    # -------------------------------------------------------------------------
    # Familias
    # -------------------------------------------------------------------------

    def test_families_upsert(self):
        status, data = self._call(
            "POST",
            "/families",
            {
                "familias": [
                    {"codigo": "TF01", "nombre": "Motor"},
                    {"codigo": "TF0101", "nombre": "Filtros", "codigo_padre": "TF01"},
                ]
            },
        )
        self.assertEqual(status, 200, data)
        self.assertTrue(data["success"], data)
        self.assertEqual(data["creados"], 2)
        child = self._family("TF0101")
        self.assertEqual(child.parent_id, self._family("TF01"))
        self.assertEqual(child.create_uid, self.user)

        # Reenvío idéntico -> sin cambios; renombrado -> actualizado
        status, data = self._call(
            "POST",
            "/families",
            {
                "familias": [
                    {"codigo": "TF01", "nombre": "Motor"},
                    {"codigo": "TF0101", "nombre": "Filtros aceite"},
                    {"codigo": "TF0101", "codigo_padre": None},
                ]
            },
        )
        self.assertEqual(
            [r["resultado"] for r in data["resultados"]],
            ["sin_cambios", "actualizado", "actualizado"],
        )
        self.assertEqual(child.name, "Filtros aceite")
        self.assertFalse(child.parent_id)

        status, data = self._call("GET", "/families", params={"codigo": "TF01"})
        self.assertEqual(data["total"], 1)
        self.assertEqual(data["familias"][0]["nombre"], "Motor")

    def test_families_errors_do_not_abort_batch(self):
        status, data = self._call(
            "POST",
            "/families",
            {
                "familias": [
                    {"codigo": "TF02"},  # falta nombre
                    {"codigo": "TF03", "nombre": "Hija", "codigo_padre": "NOEXISTE"},
                    {"codigo": "TF04", "nombre": "Válida"},
                    "no soy un objeto",
                ]
            },
        )
        self.assertEqual(status, 200)
        self.assertFalse(data["success"])
        self.assertEqual(data["errores"], 3)
        self.assertEqual(data["creados"], 1)
        self.assertTrue(self._family("TF04"))
        self.assertFalse(self._family("TF02") or self._family("TF03"))

    def test_invalid_payloads(self):
        status, data = self._call("POST", "/families", {"otra_cosa": []})
        self.assertEqual((status, data["code"]), (400, "INVALID_PAYLOAD"))
        res = self.url_open(
            PREFIX + "/products",
            data="{no json",
            headers={"Authorization": f"Bearer {self.token.token}"},
        )
        self.assertEqual((res.status_code, res.json()["code"]), (400, "INVALID_JSON"))

    # -------------------------------------------------------------------------
    # Artículos
    # -------------------------------------------------------------------------

    def test_products_upsert(self):
        self._call("POST", "/families", {"familias": [{"codigo": "TF10", "nombre": "Frenos"}]})
        status, data = self._call(
            "POST",
            "/products",
            {
                "articulos": [
                    {
                        "referencia": "TREF-001",
                        "nombre": "Pastilla de freno",
                        "codigo_barras": "8400000000017",
                        "familia": "TF10",
                        "tipo": "almacenable",
                        "precio_venta": 25.5,
                        "precio_coste": "12,30",
                        "porcentaje_iva": 17.5,
                        "disponible_tpv": True,
                    },
                    {
                        "referencia": "TSRV-001",
                        "nombre": "Mano de obra",
                        "tipo": "servicio",
                        "precio_venta": 40,
                        "porcentaje_iva": 17.5,
                    },
                ]
            },
        )
        self.assertTrue(data["success"], data)
        self.assertEqual(data["creados"], 2)
        product = self._product("TREF-001")
        self.assertEqual(product.name, "Pastilla de freno")
        self.assertEqual(product.barcode, "8400000000017")
        self.assertEqual(product.categ_id, self._family("TF10"))
        self.assertTrue(product.is_storable)
        self.assertAlmostEqual(product.list_price, 25.5)
        self.assertAlmostEqual(product.standard_price, 12.3)
        self.assertEqual(product.taxes_id, self.tax_goods)
        self.assertTrue(product.available_in_pos)
        self.assertEqual(self._product("TSRV-001").taxes_id, self.tax_service)

        # Actualización parcial: solo cambia el precio; luego archivado
        status, data = self._call(
            "POST",
            "/products",
            {
                "articulos": [
                    {"referencia": "TREF-001", "precio_venta": 27},
                    {"referencia": "TSRV-001", "activo": False},
                ]
            },
        )
        self.assertEqual(data["actualizados"], 2, data)
        self.assertAlmostEqual(product.list_price, 27)
        self.assertEqual(product.name, "Pastilla de freno")
        self.assertFalse(self._product("TSRV-001").active)

        status, data = self._call("GET", "/products", params={"referencia": "TREF-001"})
        self.assertEqual(data["total"], 1)
        item = data["articulos"][0]
        self.assertEqual(item["familia"], "TF10")
        self.assertEqual(item["tipo"], "almacenable")
        self.assertEqual(item["porcentaje_iva"], 17.5)

        status, data = self._call(
            "GET", "/products", params={"referencia": "TSRV-001"}
        )
        self.assertEqual(data["total"], 0)
        status, data = self._call(
            "GET",
            "/products",
            params={"referencia": "TSRV-001", "incluir_archivados": "1"},
        )
        self.assertEqual(data["total"], 1)

    def test_products_errors(self):
        status, data = self._call(
            "POST",
            "/products",
            {
                "articulos": [
                    {"referencia": "TREF-ERR1"},  # falta nombre
                    {"referencia": "TREF-ERR3", "nombre": "X", "porcentaje_iva": 99},
                    {"referencia": "TREF-ERR4", "nombre": "X", "tipo": "raro"},
                    {"referencia": "TREF-ERR5", "nombre": "X", "precio_venta": "abc"},
                    {"nombre": "Sin referencia"},
                ]
            },
        )
        self.assertEqual(data["errores"], 5, data)
        self.assertFalse(
            self.env["product.template"].search([("default_code", "like", "TREF-ERR")])
        )

    def test_products_without_family(self):
        self._call("POST", "/families", {"familias": [{"codigo": "TFAM1", "nombre": "Frenos"}]})
        status, data = self._call(
            "POST",
            "/products",
            {
                "articulos": [
                    {"referencia": "TFAM-A", "nombre": "X", "familia": "NOEXISTE"},
                    {"referencia": "TFAM-B", "nombre": "X", "familia": None},
                    {"referencia": "TFAM-C", "nombre": "X", "familia": ""},
                    {"referencia": "TFAM-D", "nombre": "X"},
                    {"referencia": "TFAM-E", "nombre": "X", "familia": "TFAM1"},
                ]
            },
        )
        self.assertEqual(data["errores"], 0, data)
        self.assertEqual(data["creados"], 5, data)
        results = data["resultados"]
        self.assertEqual(
            results[0]["avisos"],
            ["No existe la familia con código 'NOEXISTE': artículo guardado sin familia."],
        )
        self.assertFalse(any(r.get("avisos") for r in results[1:]), results)
        for ref in ("TFAM-A", "TFAM-B", "TFAM-C", "TFAM-D"):
            self.assertFalse(self._product(ref).categ_id, ref)
        self.assertEqual(self._product("TFAM-E").categ_id.external_code, "TFAM1")

        # Un artículo con familia pasa a no tenerla si llega sin ella o con una
        # que no existe
        status, data = self._call("POST", "/products", {"articulos": [
            {"referencia": "TFAM-E", "familia": "OTRA-NOEXISTE"}]})
        self.assertEqual(data["resultados"][0]["resultado"], "actualizado", data)
        self.assertTrue(data["resultados"][0]["avisos"])
        self.assertFalse(self._product("TFAM-E").categ_id)

    def test_user_without_rights(self):
        self.token.user_id = new_test_user(self.env, login="icgmotor_no_rights")
        status, data = self._call(
            "POST",
            "/products",
            {"articulos": [{"referencia": "TREF-NR", "nombre": "X"}]},
        )
        self.assertEqual(data["errores"], 1)
        self.assertFalse(self._product("TREF-NR"))

    # -------------------------------------------------------------------------
    # Campos GESTOOL (tipos, proveedor, medidas, lotes, descripción interna)
    # -------------------------------------------------------------------------

    def test_types_upsert(self):
        manual = self.env["product.tag"].create({"name": "TTipo Manual"})
        status, data = self._call(
            "POST",
            "/types",
            {
                "tipos": [
                    {"codigo": "TT1", "nombre": "TTipo Uno"},
                    {"codigo": "TT2", "nombre": "TTipo Manual"},  # adopta la existente
                    {"codigo": "TT3"},  # falta nombre
                ]
            },
        )
        self.assertEqual(
            [r["resultado"] for r in data["resultados"]],
            ["creado", "actualizado", "error"],
            data,
        )
        self.assertEqual(manual.external_code, "TT2")
        status, data = self._call("GET", "/types", params={"codigo": "TT1"})
        self.assertEqual(data["tipos"][0]["nombre"], "TTipo Uno")

    def test_products_gestool_fields(self):
        vendor = self.env["res.partner"].create(
            {"name": "Proveedor test", "ref": "P9990001"}
        )
        other_vendor = self.env["res.partner"].create({"name": "Otro proveedor"})
        self._call(
            "POST",
            "/types",
            {"tipos": [{"codigo": "TT10", "nombre": "TTipo Diez"}, {"codigo": "TT11", "nombre": "TTipo Once"}]},
        )
        manual_tag = self.env["product.tag"].create({"name": "TEtiqueta manual"})
        item = {
            "referencia": "TGES-001",
            "nombre": "Artículo GESTOOL",
            "tipo": "almacenable",
            "precio_coste": 10.5,
            "proveedor": "9990001",  # se encuentra como P9990001
            "tipo_articulo": "TT10",
            "descripcion_interna": "Línea 1\nLínea 2",
            "peso": 1.25,
            "volumen": 0.002,
            "largo": 20,
            "alto": 10,
            "ancho": 10,
            "control_lotes": True,
        }
        status, data = self._call("POST", "/products", {"articulos": [item]})
        self.assertTrue(data["success"], data)
        product = self._product("TGES-001")
        self.assertEqual(product.seller_ids.partner_id, vendor)
        self.assertAlmostEqual(product.seller_ids.price, 10.5)
        self.assertEqual(product.product_tag_ids.mapped("external_code"), ["TT10"])
        self.assertIn("Línea 2", product.description)
        self.assertAlmostEqual(product.weight, 1.25)
        self.assertAlmostEqual(product.product_length, 20)
        self.assertEqual(product.dimensional_uom_id, self.env.ref("uom.product_uom_cm"))
        self.assertAlmostEqual(product.volume, 0.002)
        self.assertEqual(product.tracking, "lot")

        # Reenvío idéntico -> sin cambios
        status, data = self._call("POST", "/products", {"articulos": [item]})
        self.assertEqual(data["resultados"][0]["resultado"], "sin_cambios", data)

        # Otro proveedor previo + etiqueta manual: se conservan; cambia el tipo
        self.env["product.supplierinfo"].create(
            {"partner_id": other_vendor.id, "product_tmpl_id": product.id, "sequence": 1}
        )
        product.product_tag_ids = [(4, manual_tag.id)]
        status, data = self._call(
            "POST",
            "/products",
            {"articulos": [{"referencia": "TGES-001", "proveedor": "P9990001", "precio_coste": 11, "tipo_articulo": "TT11"}]},
        )
        self.assertEqual(data["resultados"][0]["resultado"], "actualizado", data)
        self.assertEqual(product.seller_ids[0].partner_id, vendor)
        self.assertEqual(len(product.seller_ids), 2)
        self.assertAlmostEqual(product.seller_ids[0].price, 11)
        self.assertEqual(
            set(product.product_tag_ids.ids),
            {manual_tag.id, self.env["product.tag"]._icgmotor_find_by_code("TT11").id},
        )

        status, data = self._call("GET", "/products", params={"referencia": "TGES-001"})
        art = data["articulos"][0]
        self.assertEqual(art["proveedor"], "P9990001")
        self.assertEqual(art["tipo_articulo"], "TT11")
        self.assertEqual(art["unidad_dimensiones"], "cm")
        self.assertTrue(art["control_lotes"])

    def test_products_gestool_errors(self):
        status, data = self._call(
            "POST",
            "/products",
            {
                "articulos": [
                    {"referencia": "TGE-2", "nombre": "X", "tipo_articulo": "NOEXISTE"},
                    {"referencia": "TGE-3", "nombre": "X", "tipo": "servicio", "control_lotes": True},
                    {"referencia": "TGE-4", "nombre": "X", "largo": 1, "unidad_dimensiones": "pulgadas"},
                ]
            },
        )
        self.assertEqual(data["errores"], 3, data)

    def test_products_unknown_vendor_is_warning(self):
        status, data = self._call(
            "POST",
            "/products",
            {"articulos": [{"referencia": "TGE-V1", "nombre": "X", "proveedor": "NOEXISTE"}]},
        )
        self.assertTrue(data["success"], data)
        self.assertEqual(data["con_avisos"], 1)
        result = data["resultados"][0]
        self.assertEqual(result["resultado"], "creado")
        self.assertIn("sin proveedor", result["avisos"][0])
        self.assertFalse(self._product("TGE-V1").seller_ids)

    def test_family_trailing_dot_fallback(self):
        self._call("POST", "/families", {"familias": [
            {"codigo": "TDOT.A.1", "nombre": "Sin punto"},
            {"codigo": "TDOT.B.1", "nombre": "Sin punto B"},
            {"codigo": "TDOT.B.1.", "nombre": "Con punto B"},
        ]})
        status, data = self._call("POST", "/products", {"articulos": [
            {"referencia": "TDOT-1", "nombre": "X", "familia": "TDOT.A.1."},
            {"referencia": "TDOT-2", "nombre": "X", "familia": "TDOT.B.1."},
        ]})
        self.assertTrue(data["success"], data)
        self.assertEqual(self._product("TDOT-1").categ_id, self._family("TDOT.A.1"))
        # Si existe el código exacto, se usa ese
        self.assertEqual(self._product("TDOT-2").categ_id, self._family("TDOT.B.1."))

    def test_barcode_duplicate_and_zero(self):
        status, data = self._call("POST", "/products", {"articulos": [
            {"referencia": "TBC-1", "nombre": "X", "codigo_barras": "8499999000035"},
            {"referencia": "TBC-2", "nombre": "Y", "codigo_barras": "8499999000035"},
            {"referencia": "TBC-3", "nombre": "Z", "codigo_barras": "0"},
            {"referencia": "TBC-4", "nombre": "W", "codigo_barras": "0"},
        ]})
        self.assertTrue(data["success"], data)
        self.assertEqual(data["creados"], 4)
        self.assertEqual(self._product("TBC-1").barcode, "8499999000035")
        self.assertFalse(self._product("TBC-2").barcode)
        self.assertIn("TBC-1", data["resultados"][1]["avisos"][0])
        self.assertFalse(self._product("TBC-3").barcode)
        self.assertFalse(self._product("TBC-4").barcode)
        # Reenviar el mismo artículo con su propio código no es conflicto
        status, data = self._call("POST", "/products", {"articulos": [
            {"referencia": "TBC-1", "codigo_barras": "8499999000035"}]})
        self.assertEqual(data["resultados"][0]["resultado"], "sin_cambios", data)

    def test_new_products_available_in_pos_by_default(self):
        status, data = self._call("POST", "/products", {"articulos": [
            {"referencia": "TPV-1", "nombre": "Sin indicar"},
            {"referencia": "TPV-2", "nombre": "No TPV", "disponible_tpv": False},
        ]})
        self.assertTrue(data["success"], data)
        self.assertTrue(self._product("TPV-1").available_in_pos)
        self.assertFalse(self._product("TPV-2").available_in_pos)
        # Al actualizar sin la clave no se toca lo que ya tenga.
        self._product("TPV-1").available_in_pos = False
        status, data = self._call("POST", "/products", {"articulos": [
            {"referencia": "TPV-1", "nombre": "Sin indicar"}]})
        self.assertEqual(data["resultados"][0]["resultado"], "sin_cambios", data)
        self.assertFalse(self._product("TPV-1").available_in_pos)

    def test_products_without_chatter(self):
        status, data = self._call("POST", "/products", {"articulos": [
            {"referencia": "CHAT-1", "nombre": "Sin chatter", "precio_venta": 10}]})
        self.assertTrue(data["success"], data)
        template = self._product("CHAT-1")
        status, data = self._call("POST", "/products", {"articulos": [
            {"referencia": "CHAT-1", "precio_venta": 12}]})
        self.assertEqual(data["resultados"][0]["resultado"], "actualizado", data)
        records = [("product.template", template.id), ("product.product", template.product_variant_id.id)]
        for model, res_id in records:
            self.assertFalse(self.env["mail.message"].search_count(
                [("model", "=", model), ("res_id", "=", res_id)]), model)
            self.assertFalse(self.env["mail.followers"].search_count(
                [("res_model", "=", model), ("res_id", "=", res_id)]), model)
