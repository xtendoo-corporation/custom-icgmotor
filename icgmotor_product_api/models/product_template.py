# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.modules.db import FunctionStatus
from odoo.tools import float_compare, html2plaintext, is_html_empty, plaintext2html
from odoo.tools.sql import create_index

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

# clave JSON -> campo numérico de product.template
FLOAT_FIELDS = {
    "precio_venta": "list_price",
    "precio_coste": "standard_price",
    "peso": "weight",  # kg
    "volumen": "volume",  # m³
    "largo": "product_length",
    "alto": "product_height",
    "ancho": "product_width",
}
DIMENSION_KEYS = ("largo", "alto", "ancho")

# unidad_dimensiones (API) -> xmlid de uom.uom
DIMENSION_UOMS = {
    "mm": "uom.product_uom_millimeter",
    "cm": "uom.product_uom_cm",
    "m": "uom.product_uom_meter",
}
DEFAULT_DIMENSION_UOM = "cm"

# Índices para buscar entre más de 1,5 millones de artículos.
# Las búsquedas "contiene" (ilike) de Odoo van envueltas en unaccent(): solo
# un índice GIN trigram sobre la misma expresión las evita recorrer la tabla
# entera (de ~10 s a <1 s). El nombre ya lo indexa Odoo (index='trigram')
# cuando la base de datos tiene pg_trgm.
TEMPLATE_SEARCH_INDEXES = {
    "product_template_default_code_trgm_index": (
        "gin", ["unaccent(default_code) gin_trgm_ops"], ""),
    # Orden por defecto de la lista y el kanban de productos (favoritos y
    # nombre en español): sin él se ordena toda la tabla para mostrar 80.
    "product_template_list_order_index": (
        "btree",
        ["COALESCE(is_favorite, false) DESC", "COALESCE(name->>'es_ES', name->>'en_US')"],
        "active IS TRUE",
    ),
}
PRODUCT_SEARCH_INDEXES = {
    "product_product_default_code_trgm_index": (
        "gin", ["unaccent(default_code) gin_trgm_ops"], ""),
    "product_product_barcode_trgm_index": (
        "gin", ["unaccent(barcode) gin_trgm_ops"], ""),
}


def create_search_indexes(env, table, indexes):
    """Crea los índices que falten (solo si hay pg_trgm y unaccent indexable).

    En producción se crean antes a mano con CREATE INDEX CONCURRENTLY, para
    no bloquear la tabla: aquí solo se comprueba que existen.
    """
    registry = env.registry
    if not (registry.has_trigram and registry.has_unaccent == FunctionStatus.INDEXABLE):
        return
    for name, (method, expressions, where) in indexes.items():
        create_index(env.cr, name, table, expressions, method=method, where=where)


class ProductTemplate(models.Model):
    _inherit = "product.template"

    # Odoo solo indexa la referencia en las variantes. La API busca cada
    # artículo por referencia en la plantilla: sin índice, con ~1 millón de
    # productos, cada búsqueda tardaba ~0,8 s (~90 s por lote de 100).
    default_code = fields.Char(index=True)
    # point_of_sale calcula la secuencia de cada producto nuevo con
    # SELECT MAX(pos_sequence): sin índice recorre toda la tabla (~0,6 s por
    # cada artículo que crea GESTOOL).
    pos_sequence = fields.Integer(index=True)

    def init(self):
        super().init()
        create_search_indexes(self.env, self._table, TEMPLATE_SEARCH_INDEXES)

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
        warnings = []
        if "nombre" in item or not product:
            vals["name"] = get_str(item, "nombre", required=True)
        if "codigo_barras" in item:
            barcode, warning = self._icgmotor_check_barcode(
                get_str(item, "codigo_barras", allow_empty=True), product
            )
            if warning:
                warnings.append(warning)
            else:
                vals["barcode"] = barcode
        if "familia" in item:
            # Sin familia (null / "") o con una familia que no existe en Odoo,
            # el artículo se guarda igualmente sin familia (con aviso si el
            # código no existe), para no perder el artículo ni sus precios.
            family_code = get_str(item, "familia", allow_empty=True)
            family = self._icgmotor_find_family(family_code) if family_code else False
            if family_code and not family:
                warnings.append(
                    f"No existe la familia con código '{family_code}': "
                    "artículo guardado sin familia."
                )
            vals["categ_id"] = family.id if family else False
        for key, fname in FLOAT_FIELDS.items():
            if key in item:
                vals[fname] = get_float(item, key)
        # Las medidas siempre se interpretan en 'unidad_dimensiones' (cm si no
        # se indica), también al actualizar artículos que estaban en metros.
        if "unidad_dimensiones" in item or any(k in item for k in DIMENSION_KEYS):
            unit = item.get("unidad_dimensiones") or DEFAULT_DIMENSION_UOM
            if unit not in DIMENSION_UOMS:
                raise UserError(
                    "El campo 'unidad_dimensiones' debe ser uno de: "
                    + ", ".join(DIMENSION_UOMS)
                    + "."
                )
            vals["dimensional_uom_id"] = self.env.ref(DIMENSION_UOMS[unit]).id
        if "descripcion_venta" in item:
            vals["description_sale"] = get_str(
                item, "descripcion_venta", allow_empty=True
            )
        if "descripcion_interna" in item:
            text = get_str(item, "descripcion_interna", allow_empty=True)
            current = (
                html2plaintext(product.description or "").strip()
                if product and not is_html_empty(product.description)
                else ""
            )
            if not product or (text or "") != current:
                vals["description"] = plaintext2html(text) if text else False
        if "tipo_articulo" in item:
            vals["product_tag_ids"] = self._icgmotor_get_tag_ids(
                get_str(item, "tipo_articulo", allow_empty=True), product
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

        if "control_lotes" in item:
            lots = get_bool(item, "control_lotes")
            storable = vals.get("is_storable", product.is_storable)
            if lots and not storable:
                raise UserError(
                    "'control_lotes' solo se puede activar en artículos de "
                    "tipo 'almacenable'."
                )
            vals["tracking"] = "lot" if lots else "none"

        vendor = self.env["res.partner"]
        if item.get("proveedor") not in (None, ""):
            vendor, warning = self._icgmotor_find_vendor(get_str(item, "proveedor"))
            if warning:
                warnings.append(warning)

        changes = compute_changes(product, vals)
        if not product:
            changes["default_code"] = reference
            # Los artículos nuevos se venden en el TPV salvo que GESTOOL diga
            # lo contrario (así el TPV también puede sugerir sus cruces).
            changes.setdefault("available_in_pos", True)
            product, outcome = self.create(changes), "creado"
        elif changes:
            product.write(changes)
            outcome = "actualizado"
        else:
            outcome = "sin_cambios"
        # product_dimension recalcula el volumen a partir de las medidas (que
        # se guardan en la variante después): prevalece el volumen recibido.
        if "volume" in vals and float_compare(
            product.volume, vals["volume"], precision_digits=6
        ):
            product.volume = vals["volume"]
        if vendor:
            price = vals.get("standard_price")
            if product._icgmotor_set_main_vendor(vendor, price) and outcome == "sin_cambios":
                outcome = "actualizado"
        return product, outcome, warnings

    @api.model
    def _icgmotor_find_family(self, code):
        """Familia por código; si no existe, prueba sin los puntos finales.

        En GESTOOL el código de familia del artículo puede llevar el
        separador del último nivel vacío ('ELE.ELUC.1.') mientras que la
        familia se envió sin él ('ELE.ELUC.1'). Primero se busca el código
        exacto, porque ambos pueden existir como familias distintas.
        """
        Category = self.env["product.category"]
        family = Category._icgmotor_find_by_code(code)
        if not family and code.rstrip(".") and code.rstrip(".") != code:
            family = Category._icgmotor_find_by_code(code.rstrip("."))
        return family

    @api.model
    def _icgmotor_check_barcode(self, barcode, product):
        """Valida el código de barras antes de guardarlo.

        * Vacío o solo ceros ('0', '0000…'): se trata como sin código.
        * Ya asignado a otro artículo: no se guarda (el artículo sí) y se
          devuelve un aviso, en lugar de rechazar el artículo entero.

        :returns: ``(codigo, aviso)``; con aviso, el código no debe escribirse.
        """
        if not barcode or not barcode.strip("0"):
            return False, None
        clash = (
            self.env["product.product"]
            .with_context(active_test=False)
            .search(
                [("barcode", "=", barcode), ("product_tmpl_id", "not in", product.ids)],
                limit=1,
            )
        )
        if clash:
            return False, (
                f"El código de barras '{barcode}' ya lo tiene el artículo "
                f"'{clash.default_code or clash.display_name}': se guarda sin "
                "cambiar el código de barras."
            )
        return barcode, None

    @api.model
    def _icgmotor_get_tag_ids(self, type_code, product):
        """Etiquetas tras asignar el tipo de artículo ``type_code``.

        Sustituye las etiquetas gestionadas por la API (con código externo)
        y conserva las que se hayan puesto a mano en Odoo. Código vacío =
        quitar el tipo.
        """
        manual_tags = product.product_tag_ids.filtered(lambda t: not t.external_code)
        if not type_code:
            return manual_tags.ids
        tag = self.env["product.tag"]._icgmotor_find_by_code(type_code)
        if not tag:
            raise UserError(f"No existe el tipo de artículo con código '{type_code}'.")
        return (manual_tags | tag).ids

    @api.model
    def _icgmotor_find_vendor(self, code):
        """Proveedor por referencia de contacto (exacta o con prefijo 'P').

        Si no se encuentra (o es ambiguo) no es un error: el artículo se
        guarda sin tocar sus proveedores y se devuelve un aviso.

        :returns: ``(partner, aviso)``; ``partner`` vacío si hay aviso.
        """
        Partner = self.env["res.partner"].with_context(active_test=False)
        for ref in (code, f"P{code}"):
            partners = Partner.search([("ref", "=", ref)], limit=2)
            if len(partners) > 1:
                return Partner.browse(), (
                    f"Hay varios contactos con la referencia '{ref}': "
                    "no se ha asignado proveedor."
                )
            if partners:
                return partners, None
        return Partner.browse(), (
            f"No existe ningún contacto con referencia '{code}' (ni 'P{code}'): "
            "artículo guardado sin proveedor."
        )

    def _icgmotor_set_main_vendor(self, partner, price=None):
        """Deja ``partner`` como primer proveedor del artículo.

        Si ya era proveedor se actualiza su precio (si se indica); si no, se
        añade. Los demás proveedores se conservan detrás.

        :returns: ``True`` si ha cambiado algo.
        """
        self.ensure_one()
        sellers = self.seller_ids.filtered(lambda s: not s.product_id)
        main = sellers.filtered(lambda s: s.partner_id == partner)[:1]
        others = sellers - main
        changed = False
        if not main:
            main = self.env["product.supplierinfo"].create(
                {
                    "partner_id": partner.id,
                    "product_tmpl_id": self.id,
                    "price": price or 0.0,
                    "company_id": self.env.company.id,
                }
            )
            changed = True
        elif price is not None and float_compare(main.price, price, precision_digits=6):
            main.price = price
            changed = True
        if others:
            first_other = min(others.mapped("sequence"))
            if main.sequence >= first_other:
                main.sequence = first_other - 1
                changed = True
        return changed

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
            "tipo_articulo": ",".join(
                self.product_tag_ids.filtered("external_code").mapped("external_code")
            )
            or None,
            "proveedor": (self.seller_ids[:1].partner_id.ref or None)
            if self.seller_ids
            else None,
            **{key: self[fname] for key, fname in FLOAT_FIELDS.items()},
            "unidad_dimensiones": next(
                (
                    unit
                    for unit, xmlid in DIMENSION_UOMS.items()
                    if self.env.ref(xmlid) == self.dimensional_uom_id
                ),
                self.dimensional_uom_id.name or None,
            ),
            "control_lotes": self.tracking == "lot",
            "porcentaje_iva": sale_taxes[:1].amount if sale_taxes else None,
            "impuestos_venta": sale_taxes.mapped("name"),
            "descripcion_venta": self.description_sale or None,
            "descripcion_interna": (
                html2plaintext(self.description).strip()
                if not is_html_empty(self.description)
                else None
            ),
            **{key: self[fname] for key, fname in BOOL_FIELDS.items()},
            "fecha_modificacion": fields.Datetime.to_string(self.write_date),
        }
