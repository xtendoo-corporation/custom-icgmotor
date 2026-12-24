# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
from odoo.tests import Form, TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestOperatorComment(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env["res.partner"].create({
            "name": "Talleres Pérez", "is_company": True,
            "icgmotor_comment": "Paga solo al contado.", "icgmotor_show_comment": True,
        })
        cls.contact = cls.env["res.partner"].create({
            "name": "Juan", "parent_id": cls.company.id,
            "icgmotor_comment": "Llamar antes de entregar.", "icgmotor_show_comment": True,
        })
        cls.quiet = cls.env["res.partner"].create({
            "name": "Sin aviso", "icgmotor_comment": "No se muestra", "icgmotor_show_comment": False,
        })
        cls.template = cls.env["product.template"].create({
            "name": "Filtro aceite", "default_code": "TCOM-1", "type": "consu",
            "icgmotor_comment": "Comprobar referencia del motor.", "icgmotor_show_comment": True,
        })
        cls.product = cls.template.product_variant_id
        cls.plain = cls.env["product.product"].create({"name": "Sin comentario"})

    def _message(self, result):
        self.assertTrue(result, "debería mostrar el comentario")
        self.assertEqual(result["warning"]["type"], "dialog")
        return result["warning"]["message"]

    def test_warning_content(self):
        self.assertEqual(self._message(self.company._icgmotor_comment_warning()), "Paga solo al contado.")
        self.assertIn("Talleres Pérez", self.company._icgmotor_comment_warning()["warning"]["title"])
        # El contacto muestra su comentario y el de su empresa
        message = self._message(self.contact._icgmotor_comment_warning())
        self.assertIn("Llamar antes de entregar.", message)
        self.assertIn("Paga solo al contado.", message)
        # Sin marcar, vacío o solo espacios: no se muestra
        self.assertIsNone(self.quiet._icgmotor_comment_warning())
        self.quiet.write({"icgmotor_show_comment": True, "icgmotor_comment": "   "})
        self.assertIsNone(self.quiet._icgmotor_comment_warning())
        # Artículo: plantilla y variante
        self.assertEqual(self._message(self.template._icgmotor_comment_warning()), "Comprobar referencia del motor.")
        self.assertEqual(self._message(self.product._icgmotor_comment_warning()), "Comprobar referencia del motor.")
        self.assertIsNone(self.plain._icgmotor_comment_warning())

    def test_sale_order_form(self):
        with self.assertLogs("odoo.tests.form.onchange", "WARNING") as logs:
            with Form(self.env["sale.order"]) as order:
                order.partner_id = self.company
                with order.order_line.new() as line:
                    line.product_id = self.product
        output = "\n".join(logs.output)
        self.assertIn("Paga solo al contado.", output)
        self.assertIn("Comprobar referencia del motor.", output)

    def test_all_documents(self):
        partner_models = ["pos.order", "sale.order", "purchase.order", "account.move", "stock.picking"]
        for model in partner_models:
            record = self.env[model].new({"partner_id": self.company.id})
            self.assertIn("Paga solo al contado.", self._message(record._onchange_partner_id_icgmotor_comment()), model)
            empty = self.env[model].new({"partner_id": self.quiet.id})
            self.assertIsNone(empty._onchange_partner_id_icgmotor_comment(), model)
        product_models = ["pos.order.line", "sale.order.line", "purchase.order.line", "account.move.line", "stock.move"]
        for model in product_models:
            record = self.env[model].new({"product_id": self.product.id})
            self.assertIn("Comprobar referencia", self._message(record._onchange_product_id_icgmotor_comment()), model)
            empty = self.env[model].new({"product_id": self.plain.id})
            self.assertIsNone(empty._onchange_product_id_icgmotor_comment(), model)
        wizard = self.env["icgmotor.price.check"].new({"partner_id": self.contact.id, "product_tmpl_id": self.template.id})
        self.assertIn("Llamar antes de entregar.", self._message(wizard._onchange_partner_id_icgmotor_comment()))
        self.assertIn("Comprobar referencia", self._message(wizard._onchange_product_tmpl_id_icgmotor_comment()))
