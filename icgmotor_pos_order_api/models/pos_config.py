# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
from odoo import api, fields, models

GESTOOL_JOURNAL_CODE = "GEST"


class PosConfig(models.Model):
    _inherit = "pos.config"

    icgmotor_journal_id = fields.Many2one(
        comodel_name="account.journal",
        string="Diario de facturas GESTOOL",
        domain="[('type', '=', 'sale'), ('company_id', '=', company_id)]",
        check_company=True,
        help=(
            "Diario (serie) de las facturas de los tickets que llegan de "
            "GESTOOL por la API, simplificadas o no. Si se deja vacío se usa "
            "el diario de facturas del TPV."
        ),
    )

    @api.model
    def _icgmotor_setup_gestool_journal(self):
        """Crea el diario de ventas «GESTOOL» y lo asigna a los TPV.

        Se ejecuta al instalar/actualizar el módulo. No toca los TPV que ya
        tengan otro diario elegido.
        """
        Journal = self.env["account.journal"].sudo()
        for config in self.sudo().with_context(active_test=False).search([]):
            if config.icgmotor_journal_id:
                continue
            company = config.company_id
            journal = Journal.search(
                [("code", "=", GESTOOL_JOURNAL_CODE), ("company_id", "=", company.id)],
                limit=1,
            )
            if not journal:
                journal = Journal.with_company(company).create(
                    {
                        "name": "GESTOOL",
                        "code": GESTOOL_JOURNAL_CODE,
                        "type": "sale",
                        "company_id": company.id,
                        # Serie propia para las rectificativas (devoluciones)
                        "refund_sequence": True,
                        "default_account_id": config.invoice_journal_id.default_account_id.id,
                    }
                )
            config.icgmotor_journal_id = journal
