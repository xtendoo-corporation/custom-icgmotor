# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
import json

from odoo.tests import HttpCase, new_test_user, tagged

PREFIX = "/api/icgmotor/v1"


@tagged("post_install", "-at_install")
class TestPosOrderApi(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.company = env.company
        cls.user = new_test_user(
            env,
            login="icgmotor_pos_api_user",
            groups="base.group_user,point_of_sale.group_pos_manager,"
            "account.group_account_invoice,stock.group_stock_user",
        )
        Journal = env["account.journal"]
        cls.cash_journal = Journal.create(
            {"name": "TEST Caja API", "code": "TCAPI", "type": "cash"}
        )
        cls.bank_journal = Journal.create(
            {"name": "TEST Banco API", "code": "TBAPI", "type": "bank"}
        )
        Method = env["pos.payment.method"]
        cls.cash = Method.create({"name": "TEST Efectivo", "journal_id": cls.cash_journal.id})
        cls.card = Method.create({"name": "TEST Tarjeta", "journal_id": cls.bank_journal.id})
        cls.account = Method.create({"name": "TEST Cuenta", "split_transactions": True})
        cls.config = env["pos.config"].create(
            {
                "name": "TEST TPV API",
                "payment_method_ids": [(6, 0, (cls.cash | cls.card | cls.account).ids)],
                "invoice_journal_id": env["account.journal"]
                .search([("type", "=", "sale"), ("company_id", "=", cls.company.id)], limit=1)
                .id,
            }
        )
        # Como al instalar el módulo: crea/asigna el diario GESTOOL
        env["pos.config"]._icgmotor_setup_gestool_journal()
        cls.gestool_journal = cls.config.icgmotor_journal_id
        cls.user.icgmotor_pos_config_id = cls.config
        cls.token = env["icgmotor.api.token"].create(
            {"name": "Test TPV", "user_id": cls.user.id}
        )
        cls.tax21 = env["account.tax"].search(
            [
                ("type_tax_use", "=", "sale"),
                ("amount", "=", 21),
                ("amount_type", "=", "percent"),
                ("tax_scope", "=", "consu"),
                ("company_id", "=", cls.company.id),
            ],
            limit=1,
        )
        Product = env["product.product"]
        cls.product = Product.create(
            {
                "name": "TEST Filtro",
                "default_code": "TPOS-001",
                "barcode": "8499999000011",
                "type": "consu",
                "is_storable": True,
                "list_price": 10,
                "available_in_pos": True,
                "taxes_id": [(6, 0, cls.tax21.ids)],
            }
        )
        cls.customer = env["res.partner"].create(
            {"name": "TEST Cliente API", "ref": "C9990001", "vat": "ESA12345674"}
        )

    def _open_session(self):
        session = self.env["pos.session"].create(
            {"config_id": self.config.id, "user_id": self.user.id}
        )
        session.action_pos_session_open()
        # Como el cajero al validar el recuento inicial de caja
        session.set_opening_control(0, "")
        return session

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
            timeout=60,
        )
        return res.status_code, res.json()

    def _order(self, ref):
        return self.env["pos.order"].search([("icgmotor_external_ref", "=", ref)])

    def _ticket(self, ref, **extra):
        return {
            "referencia_externa": ref,
            "fecha": "2026-12-10 11:30:00",
            "lineas": [
                {"referencia": "TPOS-001", "cantidad": 2, "precio": 12.10},
                {"codigo_barras": "8499999000011", "cantidad": 1, "precio": 10, "descuento": 10},
            ],
            "pagos": [{"forma_pago": "efectivo", "importe": 33.20}],
            "total": 33.20,
            **extra,
        }

    def test_no_open_session(self):
        status, data = self._call("POST", "/pos/orders", {"pedidos": [self._ticket("TK-0")]})
        self.assertEqual((status, data["code"]), (409, "SESSION_NOT_OPEN"), data)
        status, data = self._call("GET", "/pos/session")
        self.assertFalse(data["sesion_abierta"])

    def test_simplified_ticket(self):
        session = self._open_session()
        status, data = self._call("POST", "/pos/orders", {"pedidos": [self._ticket("TK-1")]})
        self.assertEqual(status, 200, data)
        self.assertTrue(data["success"], data)
        self.assertEqual(data["creados"], 1)
        self.assertNotIn("avisos", data["resultados"][0], data)
        order = self._order("TK-1")
        self.assertEqual(order.session_id, session)
        self.assertAlmostEqual(order.amount_total, 33.20)
        self.assertAlmostEqual(order.amount_paid, 33.20)
        self.assertIn(order.state, ("paid", "done"))
        self.assertEqual(order.partner_id, self.env.ref("l10n_es.partner_simplified"))
        self.assertTrue(order.account_move)
        self.assertEqual(self.gestool_journal.code, "GEST")
        self.assertTrue(self.gestool_journal.refund_sequence)
        self.assertEqual(order.account_move.journal_id, self.gestool_journal)
        self.assertTrue(order.account_move.l10n_es_is_simplified)
        self.assertEqual(order.user_id, self.user)
        # 11:30 en Madrid (invierno) = 10:30 UTC
        self.assertEqual(str(order.date_order), "2026-12-10 10:30:00")

        # Reenvío: duplicado, no se crea otro
        status, data = self._call("POST", "/pos/orders", {"pedidos": [self._ticket("TK-1")]})
        self.assertEqual(data["resultados"][0]["resultado"], "duplicado", data)
        self.assertEqual(len(self._order("TK-1")), 1)

        status, data = self._call(
            "POST", "/pos/orders/status", {"referencias": ["TK-1", "TK-NO"]}
        )
        self.assertEqual(data["no_encontrados"], ["TK-NO"])
        self.assertEqual(data["encontrados"][0]["factura"], order.account_move.name)

        status, data = self._call("GET", "/pos/orders", params={"fecha": "2026-12-10"})
        self.assertIn("TK-1", [p["referencia_externa"] for p in data["pedidos"]])

    def test_customer_invoice_mixed_payment_and_change(self):
        self._open_session()
        ticket = self._ticket(
            "TK-2",
            cliente="9990001",  # se encuentra como C9990001
            pagos=[
                {"forma_pago": "tarjeta", "importe": 20},
                {"forma_pago": "efectivo", "importe": 20},  # 6,80 de cambio
            ],
        )
        status, data = self._call("POST", "/pos/orders", {"pedidos": [ticket]})
        self.assertTrue(data["success"], data)
        order = self._order("TK-2")
        self.assertEqual(order.partner_id, self.customer)
        self.assertFalse(order.account_move.l10n_es_is_simplified)
        self.assertEqual(order.account_move.journal_id, self.gestool_journal)
        self.assertAlmostEqual(order.amount_paid, 33.20)
        self.assertAlmostEqual(order.amount_return, 6.80)

    def test_unknown_customer_is_warning(self):
        self._open_session()
        status, data = self._call(
            "POST", "/pos/orders", {"pedidos": [self._ticket("TK-3", cliente="NOEXISTE")]}
        )
        self.assertTrue(data["success"], data)
        self.assertIn("simplificada", data["resultados"][0]["avisos"][0])
        self.assertEqual(
            self._order("TK-3").partner_id, self.env.ref("l10n_es.partner_simplified")
        )

    def test_refund(self):
        self._open_session()
        ticket = {
            "referencia_externa": "TK-DEV",
            "lineas": [{"referencia": "TPOS-001", "cantidad": -1, "precio": 12.10}],
            "pagos": [{"forma_pago": "efectivo", "importe": -12.10}],
        }
        status, data = self._call("POST", "/pos/orders", {"pedidos": [ticket]})
        self.assertTrue(data["success"], data)
        order = self._order("TK-DEV")
        self.assertAlmostEqual(order.amount_total, -12.10)
        self.assertEqual(order.account_move.move_type, "out_refund")

    def test_errors_do_not_abort_batch(self):
        self._open_session()
        pedidos = [
            self._ticket("TK-E1", lineas=[{"referencia": "NOEXISTE", "cantidad": 1, "precio": 1}]),
            self._ticket("TK-E2", pagos=[{"forma_pago": "efectivo", "importe": 5}]),
            self._ticket("TK-E3", pagos=[{"forma_pago": "bizum", "importe": 33.20}]),
            self._ticket(
                "TK-E4", pagos=[{"forma_pago": "cuenta_cliente", "importe": 33.20}]
            ),
            {"lineas": []},
            self._ticket("TK-OK"),
        ]
        status, data = self._call("POST", "/pos/orders", {"pedidos": pedidos})
        self.assertEqual(data["errores"], 5, data)
        self.assertEqual(data["creados"], 1)
        self.assertTrue(self._order("TK-OK"))
        self.assertFalse(self._order("TK-E1") | self._order("TK-E2"))

    def test_rounding_adjustment(self):
        self._open_session()
        status, data = self._call(
            "POST",
            "/pos/orders",
            {"pedidos": [self._ticket("TK-R", pagos=[{"forma_pago": "efectivo", "importe": 33.19}])]},
        )
        self.assertTrue(data["success"], data)
        self.assertIn("redondeo", data["resultados"][0]["avisos"][0])
        self.assertAlmostEqual(self._order("TK-R").amount_paid, 33.20)
