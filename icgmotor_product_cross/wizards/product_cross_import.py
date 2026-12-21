# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
"""Importador de cruces (equivalencias entre marcas) desde Excel.

Formato del Excel (el de Andel, p. ej. ``equANDAPAS-TODAS.xls``):

* una fila de cabecera con un bloque de columnas por marca:
  ``COD.INT``, ``REF.PROV``, ``REF.ANDEL`` y ``FAMILIA``;
* encima de cada ``COD.INT``, el nombre de la marca;
* debajo, una fila por artículo con sus equivalentes en cada marca.

``COD.INT`` es el código interno de Andel, que en Odoo es la referencia
interna del producto (7 dígitos con ceros a la izquierda). Todos los
productos de una fila quedan como productos opcionales unos de otros (de
venta y del TPV). Nunca se quita ningún producto opcional.
"""

import base64
import io

from odoo import fields, models
from odoo.exceptions import UserError
from odoo.tools import SQL

# Campos de product.template en los que se guardan los cruces.
TARGET_FIELDS = ("optional_product_ids", "pos_optional_product_ids")

CODE_HEADER = "COD.INT"
HEADER_KEYS = {"REF.PROV": "ref_prov", "FAMILIA": "familia"}
# Filas en las que se busca la cabecera COD.INT.
MAX_HEADER_ROW = 10


def cell_text(value):
    """Valor de celda a texto. Los números enteros pierden el '.0'."""
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def normalize_code(code):
    """Código interno de Andel tal como está en Odoo: '3362' → '0003362'."""
    code = cell_text(code)
    return code.zfill(7) if code.isdigit() else code


class IcgmotorCrossImport(models.TransientModel):
    _name = "icgmotor.cross.import"
    _description = "Importador de cruces de productos"

    file = fields.Binary(string="Fichero Excel", required=True)
    filename = fields.Char(string="Nombre del fichero")
    state = fields.Selection(
        [("draft", "Pendiente"), ("checked", "Comprobado"), ("done", "Importado")],
        default="draft",
        readonly=True,
    )
    marcas = fields.Char(string="Marcas del fichero", readonly=True)
    filas = fields.Integer(string="Filas con datos", readonly=True)
    grupos = fields.Integer(
        string="Filas con cruces en Odoo",
        readonly=True,
        help="Filas con al menos dos productos que existen en Odoo.",
    )
    codigos = fields.Integer(string="Códigos distintos en el fichero", readonly=True)
    codigos_en_odoo = fields.Integer(string="Códigos que existen en Odoo", readonly=True)
    codigos_no_encontrados = fields.Integer(
        string="Códigos que no existen en Odoo", readonly=True
    )
    productos = fields.Integer(string="Productos con cruces", readonly=True)
    relaciones = fields.Integer(
        string="Relaciones en el fichero",
        readonly=True,
        help="Parejas producto → producto opcional que salen del fichero.",
    )
    nuevas_venta = fields.Integer(string="Nuevas en productos opcionales de venta", readonly=True)
    nuevas_tpv = fields.Integer(string="Nuevas en productos opcionales del TPV", readonly=True)
    missing_ids = fields.One2many(
        "icgmotor.cross.import.missing",
        "import_id",
        string="Códigos no encontrados",
        readonly=True,
    )

    # ------------------------------------------------------------------
    # Botones
    # ------------------------------------------------------------------
    def action_check(self):
        """Analiza el fichero sin modificar ningún producto."""
        self.ensure_one()
        self._process(apply=False)
        return self._reopen()

    def action_import(self):
        self.ensure_one()
        self._process(apply=True)
        return self._reopen()

    def _reopen(self):
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
            "name": "Importador de cruces",
        }

    # ------------------------------------------------------------------
    # Proceso
    # ------------------------------------------------------------------
    def _process(self, apply):
        rows = self._read_rows()
        brands, groups = self._parse_groups(rows)
        all_codes = {item["codigo"] for group in groups for item in group["items"]}
        templates = self._find_templates(all_codes)

        pairs = set()
        sources = set()
        with_crosses = 0
        for group in groups:
            tmpl_ids = list(
                dict.fromkeys(
                    templates[item["codigo"]]
                    for item in group["items"]
                    if item["codigo"] in templates
                )
            )
            if len(tmpl_ids) < 2:
                continue
            with_crosses += 1
            for src in tmpl_ids:
                sources.add(src)
                pairs.update((src, dest) for dest in tmpl_ids if dest != src)

        new_counts = {
            fname: self._link_pairs(fname, pairs, apply) for fname in TARGET_FIELDS
        }

        missing = {}
        for group in groups:
            for item in group["items"]:
                if item["codigo"] not in templates and item["codigo"] not in missing:
                    missing[item["codigo"]] = {**item, "fila": group["fila"]}

        self.missing_ids.unlink()
        self.write(
            {
                "state": "done" if apply else "checked",
                "marcas": ", ".join(brands),
                "filas": len(groups),
                "grupos": with_crosses,
                "codigos": len(all_codes),
                "codigos_en_odoo": len(all_codes) - len(missing),
                "codigos_no_encontrados": len(missing),
                "productos": len(sources),
                "relaciones": len(pairs),
                "nuevas_venta": new_counts["optional_product_ids"],
                "nuevas_tpv": new_counts["pos_optional_product_ids"],
                "missing_ids": [
                    fields.Command.create(vals)
                    for vals in sorted(missing.values(), key=lambda v: (v["fila"], v["marca"]))
                ],
            }
        )

    def _read_rows(self):
        """Filas del primer libro del Excel (.xls o .xlsx) como listas de texto."""
        if not self.file:
            raise UserError("Selecciona el fichero Excel de cruces.")
        content = base64.b64decode(self.file)
        try:
            if content[:4] == b"\xd0\xcf\x11\xe0":  # .xls (formato antiguo)
                import xlrd

                sheet = xlrd.open_workbook(file_contents=content).sheet_by_index(0)
                return [
                    [cell_text(v) for v in sheet.row_values(r)] for r in range(sheet.nrows)
                ]
            if content[:2] == b"PK":  # .xlsx
                import openpyxl

                book = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
                sheet = book.worksheets[0]
                rows = [[cell_text(v) for v in row] for row in sheet.iter_rows(values_only=True)]
                book.close()
                return rows
        except Exception as exc:
            raise UserError(f"No se ha podido leer el fichero Excel: {exc}") from exc
        raise UserError("El fichero no es un Excel (.xls o .xlsx).")

    def _parse_groups(self, rows):
        """Marcas del fichero y una entrada por fila con sus artículos.

        :returns: ``(marcas, [{"fila": n, "items": [{codigo, marca, ref_prov, familia}]}])``
        """
        header_index = next(
            (
                index
                for index, row in enumerate(rows[:MAX_HEADER_ROW])
                if CODE_HEADER in (cell.upper() for cell in row)
            ),
            None,
        )
        if header_index is None:
            raise UserError(
                f"No se encuentra la cabecera '{CODE_HEADER}' en las primeras "
                f"{MAX_HEADER_ROW} filas. El fichero debe tener un bloque de "
                "columnas COD.INT, REF.PROV, REF.ANDEL y FAMILIA por marca."
            )
        header = [cell.upper() for cell in rows[header_index]]
        names = rows[header_index - 1] if header_index else []
        code_columns = [c for c, cell in enumerate(header) if cell == CODE_HEADER]
        blocks = []
        for position, column in enumerate(code_columns):
            end = (
                code_columns[position + 1] if position + 1 < len(code_columns) else len(header)
            )
            name = names[column].strip() if column < len(names) else ""
            if not name or name.startswith("-"):
                name = f"Columna {column + 1}"
            block = {"marca": name, "codigo": column}
            for c in range(column + 1, end):
                if header[c] in HEADER_KEYS:
                    block[HEADER_KEYS[header[c]]] = c
            blocks.append(block)

        def value(row, column):
            return row[column] if column is not None and column < len(row) else ""

        groups = []
        for index, row in enumerate(rows[header_index + 1 :], start=header_index + 2):
            items = []
            for block in blocks:
                code = normalize_code(value(row, block["codigo"]))
                if code:
                    items.append(
                        {
                            "codigo": code,
                            "marca": block["marca"],
                            "ref_prov": value(row, block.get("ref_prov")),
                            "familia": value(row, block.get("familia")),
                        }
                    )
            if items:
                groups.append({"fila": index, "items": items})
        if not groups:
            raise UserError("El fichero no tiene ninguna fila con códigos.")
        return [block["marca"] for block in blocks], groups

    def _find_templates(self, codes):
        """``{código: id de product.template}`` de los códigos que existen."""
        result = {}
        if not codes:
            return result
        variants = self.env["product.product"].search_fetch(
            [("default_code", "in", list(codes))], ["default_code", "product_tmpl_id"]
        )
        for variant in variants:
            result.setdefault(variant.default_code, variant.product_tmpl_id.id)
        return result

    def _link_pairs(self, fname, pairs, apply):
        """Añade las parejas que falten al campo many2many ``fname``.

        Se inserta directamente en la tabla de la relación: son miles de
        filas y así no se bloquean los productos (GESTOOL los está
        actualizando a la vez). Las que ya existen se respetan.

        :returns: número de parejas nuevas.
        """
        field = self.env["product.template"]._fields[fname]
        sources = sorted({src for src, _dest in pairs})
        if not sources:
            return 0
        self.env.cr.execute(
            SQL(
                "SELECT %s, %s FROM %s WHERE %s = ANY(%s)",
                SQL.identifier(field.column1),
                SQL.identifier(field.column2),
                SQL.identifier(field.relation),
                SQL.identifier(field.column1),
                sources,
            )
        )
        new_pairs = sorted(pairs - set(self.env.cr.fetchall()))
        if apply and new_pairs:
            self.env.cr.execute(
                SQL(
                    "INSERT INTO %s (%s, %s) SELECT * FROM unnest(%s::int[], %s::int[]) "
                    "ON CONFLICT DO NOTHING",
                    SQL.identifier(field.relation),
                    SQL.identifier(field.column1),
                    SQL.identifier(field.column2),
                    [src for src, _dest in new_pairs],
                    [dest for _src, dest in new_pairs],
                )
            )
            self.env["product.template"].invalidate_model([fname])
        return len(new_pairs)


class IcgmotorCrossImportMissing(models.TransientModel):
    _name = "icgmotor.cross.import.missing"
    _description = "Código del fichero de cruces que no existe en Odoo"
    _order = "fila, marca"

    import_id = fields.Many2one("icgmotor.cross.import", required=True, ondelete="cascade")
    fila = fields.Integer()
    marca = fields.Char()
    codigo = fields.Char(string="Código interno")
    ref_prov = fields.Char(string="Ref. proveedor")
    familia = fields.Char()
