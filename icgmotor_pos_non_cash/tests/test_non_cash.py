# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestNonCash(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.company = env.company
        Journal = env["account.journal"]
        cls.cash = env["pos.payment.method"].create(
            {
                "name": "TEST Efectivo",
                "journal_id": Journal.create(
                    {"name": "TEST Caja NE", "code": "TCNE", "type": "cash"}
                ).id,
            }
        )
        cls.card = env["pos.payment.method"].create(
            {
                "name": "TEST Tarjeta",
                "journal_id": Journal.create(
                    {"name": "TEST Banco NE", "code": "TBNE", "type": "bank"}
                ).id,
            }
        )
        cls.config = env["pos.config"].create(
            {
                "name": "TEST TPV no efectivo",
                "payment_method_ids": [(6, 0, (cls.cash | cls.card).ids)],
                "invoice_journal_id": Journal.search(
                    [("type", "=", "sale"), ("company_id", "=", cls.company.id)], limit=1
                ).id,
            }
        )
        env["pos.payment.method"]._icgmotor_setup_non_cash_method()
        cls.non_cash = env["pos.payment.method"].search(
            [("icgmotor_non_cash", "=", True), ("company_id", "=", cls.company.id)]
        )

    def test_setup_creates_journal_and_method(self):
        self.assertEqual(len(self.non_cash), 1)
        self.assertEqual(self.non_cash.name, "No efectivo")
        self.assertEqual(self.non_cash.journal_id.code, "ONEF")
        self.assertEqual(self.non_cash.journal_id.type, "bank")
        self.assertNotEqual(self.non_cash.journal_id, self.card.journal_id)
        self.assertIn(self.non_cash, self.config.payment_method_ids)

    def test_setup_is_idempotent(self):
        self.env["pos.payment.method"]._icgmotor_setup_non_cash_method()
        self.assertEqual(
            self.env["pos.payment.method"].search_count(
                [("icgmotor_non_cash", "=", True), ("company_id", "=", self.company.id)]
            ),
            1,
        )
        self.assertEqual(
            self.env["account.journal"].search_count(
                [("code", "=", "ONEF"), ("company_id", "=", self.company.id)]
            ),
            1,
        )
        self.assertEqual(
            self.config.payment_method_ids.filtered("icgmotor_non_cash"), self.non_cash
        )

    def test_api_kinds_do_not_mix(self):
        Order = self.env["pos.order"]
        # El método «No efectivo» va primero: «tarjeta» no debe devolverlo
        methods = self.non_cash | self.card | self.cash
        self.assertEqual(Order._icgmotor_find_payment_method(methods, "tarjeta"), self.card)
        self.assertEqual(Order._icgmotor_find_payment_method(methods, "efectivo"), self.cash)
        self.assertEqual(
            Order._icgmotor_find_payment_method(methods, "no_efectivo"), self.non_cash
        )
        self.assertEqual(
            Order._icgmotor_find_payment_method(methods, "No efectivo"), self.non_cash
        )
        self.assertIn("no_efectivo", Order._icgmotor_payment_kind_names())

    def _open_session_with_payments(self):
        session = self.env["pos.session"].create({"config_id": self.config.id})
        session.action_pos_session_open()
        product = self.env["product.product"].create(
            {"name": "TEST NE", "type": "consu", "list_price": 100.0, "available_in_pos": True, "taxes_id": [(5, 0, 0)]}
        )
        for method, amount in ((self.card, 60.0), (self.non_cash, 40.0)):
            order = self.env["pos.order"].create(
                {
                    "session_id": session.id,
                    "config_id": self.config.id,
                    "company_id": self.company.id,
                    "pricelist_id": self.config.pricelist_id.id,
                    "amount_tax": 0.0,
                    "amount_total": amount,
                    "amount_paid": 0.0,
                    "amount_return": 0.0,
                    "lines": [
                        (
                            0,
                            0,
                            {
                                "product_id": product.id,
                                "qty": 1,
                                "price_unit": amount,
                                "price_subtotal": amount,
                                "price_subtotal_incl": amount,
                            },
                        )
                    ],
                }
            )
            order.add_payment(
                {"pos_order_id": order.id, "amount": amount, "payment_method_id": method.id}
            )
            order.action_pos_order_paid()
        return session

    def test_closing_data_marks_non_cash(self):
        session = self._open_session_with_payments()
        data = session.get_closing_control_data()
        by_id = {m["id"]: m for m in data["non_cash_payment_methods"]}
        self.assertEqual(by_id[self.non_cash.id]["type"], "non_cash")
        self.assertTrue(by_id[self.non_cash.id]["icgmotor_non_cash"])
        self.assertEqual(by_id[self.non_cash.id]["amount"], 40.0)
        self.assertEqual(by_id[self.card.id]["type"], "bank")
        self.assertFalse(by_id[self.card.id].get("icgmotor_non_cash"))

    def test_close_session_without_counting_non_cash(self):
        session = self._open_session_with_payments()
        # El popup solo envía diferencias de los métodos «bank» (tarjeta)
        result = session.close_session_from_ui([(self.card.id, 0.0)])
        self.assertTrue(result.get("successful"), result)
        self.assertEqual(session.state, "closed")
