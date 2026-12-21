# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
from datetime import date
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, new_test_user, tagged

from .test_andel_api import ARTICLE, POST, FakeResponse, ok

FAMILIES = [
    {"marca": "ANDEL", "fam1": "AND", "fam2": "AFIL", "fam3": "", "fam4": "",
     "fam1desc": "ANDEL", "fam2desc": "FILTROS", "fam3desc": "", "fam4desc": ""},
    {"marca": "ANDEL", "fam1": "AND", "fam2": "APAS", "fam3": "1", "fam4": "",
     "fam1desc": "ANDEL", "fam2desc": "PASTILLAS", "fam3desc": "DEL", "fam4desc": ""},
]
TARIFFS = [
    {"idTarifa": 691, "descripcion": "ANDEL FILTROS", "fechaVigor": "20261101",
     "familia1": "AND", "familia2": "AFIL", "tipoTarifa": "0", "marcaIsi": "",
     "familiaIsi": "", "fechaPicada": ""},
    {"idTarifa": 500, "descripcion": "ANDEL GENERAL", "fechaVigor": "20250101",
     "familia1": "AND", "familia2": "", "tipoTarifa": "0", "marcaIsi": "",
     "familiaIsi": "", "fechaPicada": ""},
    {"idTarifa": 311, "descripcion": "ACEITE MULTIMARCA", "fechaVigor": "20261101",
     "familia1": "AMU", "familia2": "", "tipoTarifa": "0", "marcaIsi": "MUL",
     "familiaIsi": "", "fechaPicada": ""},
]
TARIFF_LINE = {
    "idTarifa": 691, "codInterno": "0483669", "descripcion": "ANF0001 ANDEL FILTRO",
    "refProv": "WL7296", "refAndel": "ANF0001", "ean13": "8424073293381",
    "marca": "ANDEL", "familia1": "AND", "familia2": "AFIL", "familia3": "",
    "familia4": "", "estado": "N", "lote": 1, "litrosSigaus": 0,
    "fechaVigor": "20261101", "precioVigor": 24.75, "dtoVigor": 60,
    "precioAnterior": 24.18, "dtoAnterior": 60, "refCasco": "", "netoCasco": 0,
    "provPref": 225, "sustituyeA": "", "sustituidoPor": "",
}


def response(**data):
    return FakeResponse({"success": True, **data})


@tagged("post_install", "-at_install")
class TestAndelProductTabs(TransactionCase):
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
            login="andel_tabs_user",
            groups="base.group_user,purchase.group_purchase_user",
        )
        cls.product = cls.env["product.template"].create(
            {"name": "Filtro aceite", "default_code": "0483669"}
        )
        cls.other = cls.env["product.template"].create(
            {"name": "Filtro equivalente", "default_code": "0000999"}
        )

    def _query(self, op, product=None, **context):
        product = (product or self.product).with_user(self.user)
        return getattr(product.with_context(**context), f"action_andel_query_{op}")()

    def test_defaults_come_from_last_article_lookup(self):
        with patch(POST, return_value=ok(ARTICLE)):
            self.product.action_andel_check()
        self.assertRecordValues(
            self.product,
            [
                {
                    "andel_q51_num_prov": 225,
                    "andel_q51_refer": "WL7296",
                    "andel_q52_lista": "225;WL7296",
                    "andel_q53_refer": "WL7296",
                    "andel_q54_refer": "WL7296",
                    "andel_q55_marca": "ANDEL",
                    "andel_q60_tarifa": 0,
                }
            ],
        )

    def test_query_fields_are_not_written(self):
        # Un usuario de compras no puede modificar productos, pero sí cambiar
        # los datos de la consulta (el formulario los guarda antes del botón).
        result = self.product.with_user(self.user).write(
            {"andel_q53_refer": "OTRA", "andel_q54_num_prov": 38}
        )
        self.assertTrue(result)

    def test_query_51_looks_up_article_first_and_stores_results(self):
        other = dict(ARTICLE, codInterno=999, refAndel="EQ999", marca="MANN")
        responses = [ok(ARTICLE), ok(ARTICLE, other)]
        with patch(POST, side_effect=responses) as post:
            action = self._query(51)
        first, second = (call.kwargs["json"] for call in post.call_args_list)
        self.assertEqual(first["op"], 50)
        self.assertEqual(
            {k: second[k] for k in ("op", "numProv", "refer")},
            {"op": 51, "numProv": 225, "refer": "WL7296"},
        )
        self.assertEqual(action["params"]["message"], "2 artículo(s) en Andel, 2 en Odoo.")
        self.assertEqual(action["params"]["next"]["type"], "ir.actions.act_window_close")
        results = self.product.andel_result_51_ids
        self.assertRecordValues(
            results,
            [
                {"cod_interno": 483669, "es_este_producto": True, "match_tmpl_id": self.product.id},
                {"cod_interno": 999, "es_este_producto": False, "match_tmpl_id": self.other.id},
            ],
        )
        self.assertEqual(self.other.andel_estado, "encontrado")
        self.assertEqual(results[1].action_open_product()["res_id"], self.other.id)

        # Otra consulta sustituye a la anterior y no toca otras pestañas.
        with patch(POST, return_value=ok()):
            action = self._query(51, andel_num_prov=1, andel_refer="AI20020")
        self.assertEqual(action["params"]["type"], "warning")
        self.assertFalse(self.product.andel_result_51_ids)

    def test_query_52_53_54_payloads(self):
        self.product.sudo().write({"andel_estado": "encontrado", "andel_ref_prov": "WL7296"})
        cases = [
            (52, {"andel_lista": "418;LS867B\n29;09241"},
             {"lista": [{"numProv": 418, "refer": "LS867B"}, {"numProv": 29, "refer": "09241"}]}),
            (53, {"andel_refer": " 6PK1700 "}, {"refer": "6PK1700"}),
            (53, {}, {"refer": "WL7296"}),
            (54, {"andel_num_prov": 38, "andel_refer": "LS867B"},
             {"numProv": 38, "refer": "LS867B"}),
        ]
        for op, context, expected in cases:
            with patch(POST, return_value=ok(ARTICLE)) as post:
                self._query(op, **context)
            sent = post.call_args.kwargs["json"]
            self.assertEqual(sent["op"], op)
            for key, value in expected.items():
                self.assertEqual(sent[key], value, op)
        self.assertEqual(len(self.product.andel_result_52_ids), 1)
        self.assertEqual(len(self.product.andel_result_53_ids), 1)
        self.assertEqual(len(self.product.andel_result_54_ids), 1)
        with self.assertRaisesRegex(UserError, "TecDoc"):
            self._query(54, andel_num_prov=0)

    def test_query_55_brands_and_families(self):
        self.product.sudo().write({"andel_estado": "encontrado", "andel_marca": "ANDEL"})
        Category = self.env["product.category"]
        if "external_code" in Category._fields:
            self.product.categ_id = Category.create(
                {"name": "Pastillas Andel", "external_code": "AND.APAS.1"}
            )
        with patch(POST, return_value=response(marcasYFamilias=FAMILIES)) as post:
            self._query(55, andel_marca="ANDEL", andel_fam1="AND", andel_fam2=False)
        sent = post.call_args.kwargs["json"]
        self.assertEqual((sent["op"], sent["marca"], sent["fam1"], sent["fam2"]),
                         (55, "ANDEL", "AND", ""))
        families = self.product.andel_family_ids
        self.assertEqual(families.mapped("codigo"), ["AND.AFIL", "AND.APAS.1"])
        self.assertEqual(families[1].fam2_desc, "PASTILLAS")
        if "external_code" in Category._fields:
            self.assertEqual(families.mapped("es_familia_producto"), [False, True])

    def test_query_60_finds_product_in_brand_tariffs(self):
        # Sin código de familia en la categoría: tarifas de las familias de
        # su marca en Andel, primero las de familia exacta.
        self.product.sudo().write({"andel_estado": "encontrado", "andel_marca": "ANDEL"})
        other_line = dict(TARIFF_LINE, codInterno="0000123")
        responses = [
            response(tarifaCab=TARIFFS),
            response(marcasYFamilias=FAMILIES[:1]),
            response(tarifaDet=[other_line, TARIFF_LINE]),
            response(tarifaDet=[other_line]),
        ]
        with patch(POST, side_effect=responses) as post:
            action = self._query(60, andel_tarifa=0)
        sent = [call.kwargs["json"] for call in post.call_args_list]
        self.assertEqual([s["op"] for s in sent], [60, 55, 60, 60])
        self.assertEqual([s["valor"] for s in sent if s.get("idOp") == "DWN"], ["691", "500"])
        self.assertIn("Encontrado en 1 tarifa(s)", action["params"]["message"])
        self.assertRecordValues(
            self.product.andel_tariff_ids,
            [
                {
                    "id_tarifa": 691,
                    "tarifa": "ANDEL FILTROS",
                    "cod_interno": 483669,
                    "estado": "N",
                    "precio": 24.75,
                    "descuento": 60,
                    "precio_neto": 9.9,
                    "precio_anterior": 24.18,
                    "fecha_vigor": date(2026, 11, 1),
                }
            ],
        )

    def test_query_60_given_tariff(self):
        self.product.sudo().write({"andel_estado": "encontrado"})
        with patch(POST, return_value=response(tarifaCab=TARIFFS)):
            with self.assertRaisesRegex(UserError, "ninguna tarifa con el número 9"):
                self._query(60, andel_tarifa=9)
        responses = [response(tarifaCab=TARIFFS), response(tarifaDet=[])]
        with patch(POST, side_effect=responses) as post:
            action = self._query(60, andel_tarifa=311)
        self.assertEqual(post.call_args.kwargs["json"]["valor"], "311")
        self.assertEqual(action["params"]["type"], "warning")
        self.assertIn("311 ACEITE MULTIMARCA", action["params"]["message"])
        self.product.sudo().andel_descripcion = " ** EXTINGUIDA (WL7003 FILTRO DE ACEITE)"
        responses = [response(tarifaCab=TARIFFS), response(tarifaDet=[])]
        with patch(POST, side_effect=responses):
            action = self._query(60, andel_tarifa=311)
        self.assertIn("extinguido", action["params"]["message"])

    def test_query_60_requires_numeric_reference(self):
        product = self.env["product.template"].create({"name": "Varios", "default_code": "TIPS"})
        with self.assertRaisesRegex(UserError, "no es numérica"):
            self._query(60, product=product)
