# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.icgmotor_api.tools import compute_changes, get_str


class ProductCategory(models.Model):
    _inherit = "product.category"

    external_code = fields.Char(
        string="Código externo",
        index=True,
        copy=False,
        help="Código de la familia en el programa externo (clave de la API).",
    )

    _external_code_unique = models.Constraint(
        "UNIQUE(external_code)",
        "Ya existe una familia con ese código externo.",
    )

    # -------------------------------------------------------------------------
    # API
    # -------------------------------------------------------------------------

    @api.model
    def _icgmotor_find_by_code(self, code):
        return self.search([("external_code", "=", code)], limit=1)

    @api.model
    def _icgmotor_api_upsert(self, item):
        """Crea o actualiza una familia a partir de un elemento JSON.

        Campos: ``codigo`` (clave, obligatorio), ``nombre`` (obligatorio al
        crear), ``codigo_padre`` (``null``/``""`` = familia raíz). Solo se
        modifican los campos presentes en ``item``.

        :returns: ``(categoria, resultado)`` con resultado ``creado``,
            ``actualizado`` o ``sin_cambios``.
        """
        code = get_str(item, "codigo", required=True)
        category = self._icgmotor_find_by_code(code)
        vals = {}
        if "nombre" in item or not category:
            vals["name"] = get_str(item, "nombre", required=True)
        if "codigo_padre" in item:
            parent_code = get_str(item, "codigo_padre", allow_empty=True)
            parent = self.browse()
            if parent_code:
                if parent_code == code:
                    raise UserError("Una familia no puede ser su propio padre.")
                parent = self._icgmotor_find_by_code(parent_code)
                if not parent:
                    raise UserError(
                        f"No existe la familia padre con código '{parent_code}'. "
                        "Envía las familias padre antes que las hijas."
                    )
            vals["parent_id"] = parent.id
        changes = compute_changes(category, vals)
        if not category:
            changes["external_code"] = code
            return self.create(changes), "creado"
        if not changes:
            return category, "sin_cambios"
        category.write(changes)
        return category, "actualizado"

    def _icgmotor_api_to_dict(self):
        self.ensure_one()
        return {
            "id": self.id,
            "codigo": self.external_code or None,
            "nombre": self.name,
            "nombre_completo": self.complete_name,
            "codigo_padre": self.parent_id.external_code or None,
            "fecha_modificacion": fields.Datetime.to_string(self.write_date),
        }
