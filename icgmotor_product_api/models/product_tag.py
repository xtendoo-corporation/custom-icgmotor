# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
"""Tipos de artículo del programa externo (CCODTIP en GESTOOL).

Se guardan como etiquetas de producto con un código externo, para no
mezclarlos con las familias (categorías).
"""

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.icgmotor_api.tools import get_str


class ProductTag(models.Model):
    _inherit = "product.tag"

    external_code = fields.Char(
        string="Código externo",
        index=True,
        copy=False,
        help="Código del tipo de artículo en el programa externo (clave de la API).",
    )

    _external_code_unique = models.Constraint(
        "UNIQUE(external_code)",
        "Ya existe un tipo de artículo con ese código externo.",
    )

    @api.model
    def _icgmotor_find_by_code(self, code):
        return self.search([("external_code", "=", code)], limit=1)

    @api.model
    def _icgmotor_api_upsert(self, item):
        """Crea o actualiza un tipo de artículo: ``codigo`` y ``nombre``.

        Si ya existe en Odoo una etiqueta sin código con el mismo nombre, se
        le asigna el código en lugar de crear otra.
        """
        code = get_str(item, "codigo", required=True)
        tag = self._icgmotor_find_by_code(code)
        if not tag:
            name = get_str(item, "nombre", required=True)
            same_name = self.search([("name", "=ilike", name)], limit=1)
            if same_name.external_code:
                raise UserError(
                    f"Ya existe el tipo '{name}' con otro código "
                    f"('{same_name.external_code}')."
                )
            if same_name:
                same_name.external_code = code
                return same_name, "actualizado"
            return self.create({"name": name, "external_code": code}), "creado"
        if "nombre" in item:
            name = get_str(item, "nombre", required=True)
            if tag.name != name:
                tag.name = name
                return tag, "actualizado"
        return tag, "sin_cambios"

    def _icgmotor_api_to_dict(self):
        self.ensure_one()
        return {
            "id": self.id,
            "codigo": self.external_code or None,
            "nombre": self.name,
            "fecha_modificacion": fields.Datetime.to_string(self.write_date),
        }
