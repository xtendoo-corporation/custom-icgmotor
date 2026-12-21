# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
import base64
import io

import openpyxl

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

HEADER_NAMES = ["ANDAPAS", "----- ", "----- ", "----- ", "TRW", "----- ", "----- ", "----- ",
                "TEXTAR", "----- ", "----- ", "----- "]
HEADER = ["COD.INT", "REF.PROV", "REF.ANDEL", "FAMILIA"] * 3


def xlsx(rows):
    book = openpyxl.Workbook()
    sheet = book.active
    for row in rows:
        sheet.append(row)
    buffer = io.BytesIO()
    book.save(buffer)
    return base64.b64encode(buffer.getvalue())


@tagged("post_install", "-at_install")
class TestProductCrossImport(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Product = cls.env["product.template"]
        cls.andel = Product.create({"name": "Pastilla Andel", "default_code": "0003362"})
        cls.trw = Product.create({"name": "Pastilla TRW", "default_code": "0064919"})
        cls.textar = Product.create({"name": "Pastilla Textar", "default_code": "0485105"})
        cls.andel2 = Product.create({"name": "Pastilla Andel 2", "default_code": "0003363"})
        cls.trw2 = Product.create({"name": "Pastilla TRW 2", "default_code": "0065029"})
        cls.other = Product.create({"name": "Otro"})
        cls.andel.optional_product_ids = cls.other

    def _wizard(self, rows):
        return self.env["icgmotor.cross.import"].create(
            {"file": xlsx(rows), "filename": "cruces.xlsx"}
        )

    def _rows(self):
        return [
            HEADER_NAMES,
            HEADER,
            ["0003362", "180002", "180002", "AND APAS", "0064919", "GDB332", "", "FRE FTRW",
             "0485105", "2003801", "", "FRE FTEX"],
            # Código numérico sin ceros (como lo guarda Excel) y uno que no existe.
            [3363, "180011", "180011", "AND APAS", "0065029", "GDB407", "", "FRE FTRW",
             "9999999", "2001104", "", "FRE FTEX"],
            # Solo un producto: no hay cruce.
            ["0003364", "180020", "180020", "AND APAS"] + [""] * 8,
            [""] * 12,
        ]

    def test_check_does_not_modify(self):
        wizard = self._wizard(self._rows())
        wizard.action_check()
        self.assertRecordValues(
            wizard,
            [
                {
                    "state": "checked",
                    "marcas": "ANDAPAS, TRW, TEXTAR",
                    "filas": 3,
                    "grupos": 2,
                    "codigos": 7,
                    "codigos_en_odoo": 5,
                    "codigos_no_encontrados": 2,
                    "productos": 5,
                    "relaciones": 8,
                    "nuevas_venta": 8,
                    "nuevas_tpv": 8,
                }
            ],
        )
        self.assertEqual(
            wizard.missing_ids.mapped("codigo"), ["9999999", "0003364"]
        )
        self.assertEqual(wizard.missing_ids[0].marca, "TEXTAR")
        self.assertEqual(wizard.missing_ids[0].fila, 4)
        self.assertEqual(self.andel.optional_product_ids, self.other)
        self.assertFalse(self.trw.pos_optional_product_ids)

    def test_import_links_all_products_of_each_row(self):
        wizard = self._wizard(self._rows())
        wizard.action_import()
        self.assertEqual(wizard.state, "done")
        self.assertEqual(
            self.andel.optional_product_ids, self.other | self.trw | self.textar
        )
        self.assertEqual(self.andel.pos_optional_product_ids, self.trw | self.textar)
        self.assertEqual(self.textar.optional_product_ids, self.andel | self.trw)
        self.assertEqual(self.andel2.pos_optional_product_ids, self.trw2)
        self.assertEqual(self.trw2.optional_product_ids, self.andel2)

        # Repetir la importación no duplica nada.
        again = self._wizard(self._rows())
        again.action_import()
        self.assertEqual((again.nuevas_venta, again.nuevas_tpv), (0, 0))
        self.assertEqual(len(self.andel.optional_product_ids), 3)

    def test_invalid_files(self):
        with self.assertRaisesRegex(UserError, "COD.INT"):
            self._wizard([["A", "B"], ["1", "2"]]).action_check()
        wizard = self.env["icgmotor.cross.import"].create(
            {"file": base64.b64encode(b"hola"), "filename": "x.txt"}
        )
        with self.assertRaisesRegex(UserError, "no es un Excel"):
            wizard.action_check()

    def test_product_form_shows_crosses_as_list(self):
        arch = self.env["product.template"].get_views([(False, "form")])["views"]["form"]["arch"]
        for fname in ("optional_product_ids", "pos_optional_product_ids"):
            self.assertIn(f'name="{fname}"', arch)
            self.assertNotIn(f'name="{fname}" widget="many2many_tags"', arch)
        self.assertIn('name="cross_sell"', arch)
        self.assertIn('name="cross_sell_pos"', arch)
