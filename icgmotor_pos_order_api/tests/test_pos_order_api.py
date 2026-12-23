# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
import json

from odoo.exceptions import UserError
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
        # Como el TPV de producción: sin tarifa y, si está el TPV convencional,
        # en modo backend (exige cliente, tarifa y líneas en los pedidos).
        cls.config.pricelist_id = False
        if "pos_non_touch" in cls.config._fields:
            cls.config.pos_non_touch = True
        # Como en producción: diario de simplificadas de l10n_es_pos (los
        # tickets de GESTOOL deben ir igualmente al diario GESTOOL).
        cls.config.l10n_es_simplified_invoice_journal_id = cls.config.invoice_journal_id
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

    def test_gestool_session_000(self):
        """Sin caja abierta: la API crea y reutiliza la sesión 000 del TPV."""
        Session = self.env["pos.session"]
        status, data = self._call("GET", "/pos/session")
        self.assertEqual((status, data["code"]), (200, "SESSION_NOT_CREATED"), data)
        self.assertFalse(data["sesion_abierta"])
        # El cajero tiene su caja abierta; los tickets de la API no van a ella.
        cashier = self._open_session()

        status, data = self._call("POST", "/pos/orders", {"pedidos": [self._ticket("TK-0")]})
        self.assertTrue(data["success"], data)
        result = data["resultados"][0]
        self.assertEqual(
            (result["punto_venta"], result["sesion"]), ("TEST TPV API", "TEST TPV API/000")
        )
        session = self._order("TK-0").session_id
        self.assertRecordValues(
            session,
            [
                {
                    "name": "TEST TPV API/000",
                    "state": "opened",
                    "rescue": True,
                    "icgmotor_gestool": True,
                    "config_id": self.config.id,
                }
            ],
        )
        # La 000 no cuenta como sesión del cajero (ni choca con la suya).
        self.assertEqual(self.config.current_session_id, cashier)

        # Los siguientes tickets van a la misma sesión 000, no a la del cajero.
        self._call("POST", "/pos/orders", {"pedidos": [self._ticket("TK-0B")]})
        self.assertEqual(self._order("TK-0B").session_id, session)
        self.assertEqual(Session.search_count([("icgmotor_gestool", "=", True)]), 1)

        status, data = self._call("GET", "/pos/session")
        self.assertEqual(data["code"], "SESSION_OPEN", data)
        self.assertEqual((data["sesion"], data["tickets"]), ("TEST TPV API/000", 2))
        self.assertAlmostEqual(data["importe_total"], 66.40)

        # Un pedido del TPV de una sesión ya cerrada nunca cae en la 000
        # (Odoo cogería la sesión abierta más reciente, que es la 000).
        closed = Session.create(
            {
                "config_id": self.config.id,
                "name": "TEST cerrada",
                "state": "closed",
                "start_at": "2026-12-01 08:00:00",
            }
        )
        offline = {"session_id": closed.id, "uuid": "x", "amount_total": 0}
        Order = self.env["pos.order"]
        self.assertEqual(Order._get_valid_session(offline), cashier)
        cashier.action_pos_session_closing_control()
        self.assertEqual(cashier.state, "closed")
        with self.assertRaises(UserError):
            Order._get_valid_session(offline)

        # Cierre manual de la 000: se contabiliza sin descuadre de caja y el
        # siguiente ticket abre otra sesión 000.
        session.action_pos_session_closing_control()
        self.assertEqual(session.state, "closed")
        self.assertTrue(session.move_id)
        self.assertFalse(session.cash_register_difference)
        self._call("POST", "/pos/orders", {"pedidos": [self._ticket("TK-0C")]})
        new_session = self._order("TK-0C").session_id
        self.assertNotEqual(new_session, session)
        self.assertEqual(
            (new_session.name, new_session.state), ("TEST TPV API/000", "opened")
        )

    def test_punto_venta_by_name(self):
        config2 = self.env["pos.config"].create(
            {
                "name": "TEST TPV Taller",
                "payment_method_ids": [(6, 0, (self.card | self.account).ids)],
                "invoice_journal_id": self.config.invoice_journal_id.id,
            }
        )
        pedidos = [
            self._ticket(
                "TK-P1",
                punto_venta="test tpv taller",  # sin distinguir mayúsculas
                pagos=[{"forma_pago": "tarjeta", "importe": 33.20}],
            ),
            self._ticket("TK-P2", punto_venta="TEST TPV API"),
            self._ticket("TK-P3"),  # sin punto_venta: TPV del usuario
            self._ticket("TK-P4", punto_venta="NO EXISTE"),
        ]
        status, data = self._call("POST", "/pos/orders", {"pedidos": pedidos})
        self.assertEqual((data["creados"], data["errores"]), (3, 1), data)
        self.assertEqual(self._order("TK-P1").session_id.name, "TEST TPV Taller/000")
        self.assertEqual(self._order("TK-P1").config_id, config2)
        self.assertEqual(self._order("TK-P2").session_id, self._order("TK-P3").session_id)
        self.assertEqual(self._order("TK-P2").session_id.name, "TEST TPV API/000")
        self.assertIn("NO EXISTE", data["resultados"][3]["mensaje"])
        self.assertIn("TEST TPV Taller", data["resultados"][3]["mensaje"])

        status, data = self._call("GET", "/pos/orders", params={"punto_venta": "TEST TPV Taller"})
        self.assertEqual([p["referencia_externa"] for p in data["pedidos"]], ["TK-P1"])
        self.assertEqual(data["pedidos"][0]["punto_venta"], "TEST TPV Taller")
        status, data = self._call("GET", "/pos/session", params={"punto_venta": "TEST TPV Taller"})
        self.assertEqual((data["sesion"], data["tickets"]), ("TEST TPV Taller/000", 1), data)
        status, data = self._call("GET", "/pos/session", params={"punto_venta": "NO EXISTE"})
        self.assertEqual((status, data["code"]), (404, "POS_NOT_FOUND"), data)

    def test_simplified_ticket(self):
        status, data = self._call("POST", "/pos/orders", {"pedidos": [self._ticket("TK-1")]})
        self.assertEqual(status, 200, data)
        self.assertTrue(data["success"], data)
        self.assertEqual(data["creados"], 1)
        self.assertNotIn("avisos", data["resultados"][0], data)
        order = self._order("TK-1")
        self.assertEqual(order.session_id.name, "TEST TPV API/000")
        self.assertAlmostEqual(order.amount_total, 33.20)
        self.assertAlmostEqual(order.amount_paid, 33.20)
        self.assertIn(order.state, ("paid", "done"))
        self.assertEqual(order.partner_id, self.env.ref("l10n_es.partner_simplified"))
        self.assertTrue(order.account_move)
        self.assertEqual(self.gestool_journal.code, "GEST")
        self.assertTrue(self.gestool_journal.refund_sequence)
        self.assertEqual(order.account_move.journal_id, self.gestool_journal)
        self.assertTrue(order.account_move.l10n_es_is_simplified)
        self.assertTrue(order.is_l10n_es_simplified_invoice)
        self.assertEqual(order.account_move.state, "posted")
        # Sin PDF al importar (se genera al imprimir o enviar)
        self.assertFalse(order.account_move.invoice_pdf_report_id)
        self.assertEqual(order.user_id, self.user)
        # TPV sin tarifa: la tarifa por defecto (la primera)
        self.assertEqual(
            order.pricelist_id,
            self.env["product.pricelist"].search(
                [("company_id", "in", (self.company.id, False))], order="sequence, id", limit=1
            ),
        )
        self.assertTrue(order.pricelist_id)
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
        self.assertFalse(order.is_l10n_es_simplified_invoice)
        self.assertEqual(order.account_move.journal_id, self.gestool_journal)
        self.assertAlmostEqual(order.amount_paid, 33.20)
        self.assertAlmostEqual(order.amount_return, 6.80)

    def test_unknown_customer_is_warning(self):
        status, data = self._call(
            "POST", "/pos/orders", {"pedidos": [self._ticket("TK-3", cliente="NOEXISTE")]}
        )
        self.assertTrue(data["success"], data)
        self.assertIn("simplificada", data["resultados"][0]["avisos"][0])
        self.assertEqual(
            self._order("TK-3").partner_id, self.env.ref("l10n_es.partner_simplified")
        )

    def test_refund(self):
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
        status, data = self._call(
            "POST",
            "/pos/orders",
            {"pedidos": [self._ticket("TK-R", pagos=[{"forma_pago": "efectivo", "importe": 33.19}])]},
        )
        self.assertTrue(data["success"], data)
        self.assertIn("redondeo", data["resultados"][0]["avisos"][0])
        self.assertAlmostEqual(self._order("TK-R").amount_paid, 33.20)
