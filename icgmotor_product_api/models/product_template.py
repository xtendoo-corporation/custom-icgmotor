# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare

from odoo.addons.icgmotor_api.tools import (
    compute_changes,
    get_bool,
    get_float,
    get_str,
)

# tipo (API) -> (type, is_storable) en Odoo
PRODUCT_TYPES = {
    "almacenable": ("consu", True),
    "consumible": ("consu", False),
    "servicio": ("service", False),
}

# clave JSON -> campo booleano de product.template
BOOL_FIELDS = {
    "activo": "active",
    "disponible_venta": "sale_ok",
    "disponible_compra": "purchase_ok",
    "disponible_tpv": "available_in_pos",
}


class ProductTemplate(models.Model):
    _inherit = "product.template"

    # -------------------------------------------------------------------------
    # API
    # -------------------------------------------------------------------------

    @api.model
    def _icgmotor_api_upsert(self, item):
        """Crea o actualiza un artículo a partir de un elemento JSON.

        La clave es ``referencia`` (referencia interna / ``default_code``).
        Solo se modifican los campos presentes en ``item``; al crear es
        obligatorio ``nombre``. Los artículos archivados también se encuentran
        (y se pueden reactivar con ``"activo": true``).

        :returns: ``(plantilla, resultado)`` con resultado ``creado``,
            ``actualizado`` o ``sin_cambios``.
        """
        reference = get_str(item, "referencia", required=True)
        product = self.with_context(active_test=False).search(
            [("default_code", "=", reference)], limit=2
        )
        if len(product) > 1:
            raise UserError(
                f"Hay varios artículos con la referencia '{reference}' en Odoo. "
                "Corrígelo manualmente antes de sincronizar."
            )
        vals = {}
        if "nombre" in item or not product:
            vals["name"] = get_str(item, "nombre", required=True)
        if "codigo_barras" in item:
            vals["barcode"] = get_str(item, "codigo_barras", allow_empty=True)
        if "familia" in item:
            family_code = get_str(item, "familia", required=True)
            family = self.env["product.category"]._icgmotor_find_by_code(family_code)
            if not family:
                raise UserError(f"No existe la familia con código '{family_code}'.")
            vals["categ_id"] = family.id
        if "precio_venta" in item:
            vals["list_price"] = get_float(item, "precio_venta")
        if "precio_coste" in item:
            vals["standard_price"] = get_float(item, "precio_coste")
        if "descripcion_venta" in item:
            vals["description_sale"] = get_str(
                item, "descripcion_venta", allow_empty=True
            )
        if "tipo" in item:
            product_type = item.get("tipo")
            if product_type not in PRODUCT_TYPES:
                raise UserError(
                    "El campo 'tipo' debe ser uno de: "
                    + ", ".join(PRODUCT_TYPES)
                    + "."
                )
            vals["type"], vals["is_storable"] = PRODUCT_TYPES[product_type]
        for key, fname in BOOL_FIELDS.items():
            if key in item:
                vals[fname] = get_bool(item, key)
        if "porcentaje_iva" in item:
            scope = vals.get("type") or product.type or "consu"
            vals["taxes_id"] = self._icgmotor_get_sale_tax_ids(
                item.get("porcentaje_iva"), scope, product
            )

        changes = compute_changes(product, vals)
        if not product:
            changes["default_code"] = reference
            return self.create(changes), "creado"
        if not changes:
            return product, "sin_cambios"
        product.write(changes)
        return product, "actualizado"

    @api.model
    def _icgmotor_get_sale_tax_ids(self, percent, scope, product):
        """Ids de impuestos de venta a asignar para ``porcentaje_iva``.

        Se busca un impuesto de venta porcentual de la compañía actual con ese
        importe, priorizando el ámbito del artículo (``B`` bienes / ``S``
        servicios en l10n_es) y el impuesto de venta por defecto de la
        compañía. ``null`` deja el artículo sin impuestos de venta. Los
        impuestos de otras compañías que ya tuviera el artículo se conservan.
        """
        company = self.env.company
        other_company_taxes = product.taxes_id.filtered(
            lambda t: t.company_id != company
        )
        if percent is None:
            return other_company_taxes.ids
        percent = get_float({"porcentaje_iva": percent}, "porcentaje_iva")
        candidates = (
            self.env["account.tax"]
            .search(
                [
                    ("type_tax_use", "=", "sale"),
                    ("amount_type", "=", "percent"),
                    ("company_id", "=", company.id),
                    ("tax_scope", "in", [scope, False]),
                ]
            )
            .filtered(lambda t: float_compare(t.amount, percent, precision_digits=4) == 0)
        )
        if not candidates:
            raise UserError(
                f"No existe un impuesto de venta del {percent:g}% en la compañía "
                f"'{company.name}'."
            )
        tax = candidates.sorted(
            lambda t: (
                t.tax_scope != scope,
                t != company.account_sale_tax_id,
                t.sequence,
                t.id,
            )
        )[0]
        return (other_company_taxes | tax).ids

    def _icgmotor_api_to_dict(self):
        self.ensure_one()
        sale_taxes = self.taxes_id.filtered(
            lambda t: t.company_id == self.env.company and t.type_tax_use == "sale"
        )
        product_type = next(
            (
                key
                for key, (otype, storable) in PRODUCT_TYPES.items()
                if otype == self.type and storable == self.is_storable
            ),
            self.type,
        )
        return {
            "id": self.id,
            "referencia": self.default_code or None,
            "nombre": self.name,
            "codigo_barras": self.barcode or None,
            "familia": self.categ_id.external_code or None,
            "familia_nombre": self.categ_id.complete_name or None,
            "tipo": product_type,
            "precio_venta": self.list_price,
            "precio_coste": self.standard_price,
            "porcentaje_iva": sale_taxes[:1].amount if sale_taxes else None,
            "impuestos_venta": sale_taxes.mapped("name"),
            "descripcion_venta": self.description_sale or None,
            **{key: self[fname] for key, fname in BOOL_FIELDS.items()},
            "fecha_modificacion": fields.Datetime.to_string(self.write_date),
        }
