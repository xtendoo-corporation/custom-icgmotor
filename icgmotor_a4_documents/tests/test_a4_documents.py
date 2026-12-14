import re

from odoo.tests import tagged
from odoo.addons.base.tests.common import BaseCommon

TICKET_REPORTS = [
    'pos_conventional_receipt_custom.action_factura_simplificada_80mm',
    'pos_conventional_receipt_custom.action_factura_simplificada_80mm_pdf',
    'pos_conventional_receipt_custom.action_report_pos_order_80mm',
]
# Facturas, albaranes y resto de documentos comerciales.
STANDARD_REPORTS = [
    'account.account_invoices',
    'account.account_invoices_without_payment',
    'stock.action_report_delivery',
    'stock.action_report_picking',
    'sale.action_report_saleorder',
    'purchase.action_report_purchase_order',
]


@tagged('post_install', '-at_install')
class TestA4Documents(BaseCommon):

    def _assert_a4(self, report):
        paperformat = report.paperformat_id or report.env.company.paperformat_id
        self.assertEqual(
            paperformat.format, 'A4',
            f"{report.report_name} no sale en A4 ({paperformat.display_name})")
        self.assertFalse(paperformat.page_width or paperformat.page_height)

    def test_tickets_use_a4_paperformat(self):
        for xmlid in TICKET_REPORTS:
            self._assert_a4(self.env.ref(xmlid))

    def test_invoices_pickings_and_orders_use_a4(self):
        for xmlid in STANDARD_REPORTS:
            self._assert_a4(self.env.ref(xmlid))

    def test_simplified_invoice_ticket_renders(self):
        partner = self.env['res.partner'].create({'name': 'Cliente ticket'})
        product = self.env['product.product'].create(
            {'name': 'Producto ticket', 'list_price': 12.0})
        move = self.env['account.move'].create({
            'move_type': 'out_invoice',
            'partner_id': partner.id,
            'invoice_line_ids': [(0, 0, {'product_id': product.id, 'quantity': 2})],
        })
        move.action_post()
        report = self.env.ref(
            'pos_conventional_receipt_custom.action_factura_simplificada_80mm')
        html = report._render_qweb_html(report.report_name, move.ids)[0].decode()
        # No debe quedar ningún @page de 80 mm.
        self.assertIn('size: A4 portrait', html)
        page_rules = re.findall(r'@page[^}]*}', html)
        self.assertEqual(len(page_rules), 1, page_rules)
        self.assertNotIn('80mm', page_rules[0])
        # !important dentro de @page invalida la regla y el navegador usaría 80 mm.
        page_rule = html[html.index('size: A4'):].split('}')[0]
        self.assertNotIn('important', page_rule)
        # El logo no debe quedar como un bloque negro.
        self.assertIn('filter: none !important', html)
        self.assertIn(move.name, html)
