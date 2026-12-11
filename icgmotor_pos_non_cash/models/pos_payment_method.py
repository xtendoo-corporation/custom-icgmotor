# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
import logging

from odoo import api, fields, models

_logger = logging.getLogger(__name__)

NON_CASH_JOURNAL_CODE = "ONEF"
NON_CASH_JOURNAL_NAME = "Cobros no efectivo"
NON_CASH_METHOD_NAME = "No efectivo"


class PosPaymentMethod(models.Model):
    _inherit = "pos.payment.method"

    icgmotor_non_cash = fields.Boolean(
        string="No efectivo (transferencia, cheque, Bizum…)",
        help=(
            "Marca el método genérico para cobros que no son ni efectivo ni "
            "tarjeta. No se confunde con «tarjeta» al registrar pagos por la "
            "API y en el cierre de caja se muestra aparte, sin recuento."
        ),
    )

    @api.model
    def _icgmotor_setup_non_cash_method(self):
        """Crea el diario y el método «No efectivo» y lo añade a los TPV.

        Se ejecuta al instalar/actualizar el módulo y es idempotente. Los TPV
        con una sesión abierta se omiten (Odoo no permite cambiar sus métodos
        de pago): se completan en la siguiente actualización del módulo.
        """
        Journal = self.env["account.journal"].sudo()
        Method = self.sudo().with_context(active_test=False)
        for company in self.env["res.company"].sudo().search([]):
            journal = Journal.search(
                [("code", "=", NON_CASH_JOURNAL_CODE), ("company_id", "=", company.id)],
                limit=1,
            )
            if not journal:
                journal = Journal.with_company(company).create(
                    {
                        "name": NON_CASH_JOURNAL_NAME,
                        "code": NON_CASH_JOURNAL_CODE,
                        "type": "bank",
                        "company_id": company.id,
                    }
                )
            method = Method.search(
                [("icgmotor_non_cash", "=", True), ("company_id", "=", company.id)],
                limit=1,
            )
            if not method:
                method = Method.with_company(company).create(
                    {
                        "name": NON_CASH_METHOD_NAME,
                        "journal_id": journal.id,
                        "company_id": company.id,
                        "icgmotor_non_cash": True,
                    }
                )
            configs = (
                self.env["pos.config"]
                .sudo()
                .with_context(active_test=False)
                .search([("company_id", "=", company.id)])
            )
            for config in configs - method.config_ids:
                if config.has_active_session:
                    _logger.warning(
                        "TPV «%s» con sesión abierta: «%s» no se ha añadido; "
                        "actualiza el módulo tras cerrar la sesión.",
                        config.name,
                        method.name,
                    )
                    continue
                config.payment_method_ids = [(4, method.id)]
