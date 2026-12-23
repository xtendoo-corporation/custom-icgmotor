# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
"""Registro en el TPV de Odoo de ventas ya cobradas en un programa externo.

Cada pedido se crea en la sesión 000 del TPV (ver ``pos_session.py``), se
paga con los pagos
recibidos, genera su albarán (salida de stock) y siempre su factura:
simplificada (contacto «Simplified invoice partner» de l10n_es) si no llega
cliente, o a nombre del cliente si llega.

Los precios de las líneas llegan **con IVA incluido** y el descuento es un %
sobre la línea. La base se guarda sin redondear en ``price_unit`` para que el
total de Odoo coincida con el del ticket.
"""

import logging
from datetime import datetime

import pytz

from odoo import Command, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare, float_is_zero

from odoo.addons.icgmotor_api.tools import get_float, get_str

_logger = logging.getLogger(__name__)

# Diferencia máxima (en moneda) entre pagos y total de Odoo que se ajusta
# automáticamente como redondeo. Por encima, el pedido se rechaza.
ROUNDING_TOLERANCE = 0.02

# forma_pago (API) -> tipo de método de pago de Odoo
PAYMENT_KINDS = {
    "efectivo": "cash",
    "tarjeta": "bank",
    "cuenta_cliente": "pay_later",
}


class PosOrder(models.Model):
    _inherit = "pos.order"

    icgmotor_external_ref = fields.Char(
        string="Referencia externa (API)",
        index=True,
        copy=False,
        readonly=True,
        help="Número de ticket del programa externo (clave de la API).",
    )

    _icgmotor_external_ref_unique = models.Constraint(
        "UNIQUE(icgmotor_external_ref)",
        "Ya existe un pedido de TPV con esa referencia externa.",
    )

    # -------------------------------------------------------------------------
    # Alta
    # -------------------------------------------------------------------------

    @api.model
    def _icgmotor_api_create(self, item, session):
        """Crea, paga y factura un pedido en ``session``.

        :returns: ``(pedido, resultado, avisos)``; resultado ``creado`` o
            ``duplicado`` (la referencia externa ya existía: no se crea nada).
        """
        ref = get_str(item, "referencia_externa", required=True)
        existing = self.search([("icgmotor_external_ref", "=", ref)], limit=1)
        if existing:
            return existing, "duplicado", []

        warnings = []
        config = session.config_id
        customer, warning = self._icgmotor_find_customer(item)
        if warning:
            warnings.append(warning)
        invoice_partner = customer or self.env.ref("l10n_es.partner_simplified")
        fiscal_position = (
            customer.property_account_position_id or config.default_fiscal_position_id
        )

        lines = item.get("lineas")
        if not isinstance(lines, list) or not lines:
            raise UserError("El campo 'lineas' debe ser una lista no vacía.")
        line_commands = [
            Command.create(
                self._icgmotor_prepare_line(line, index, config, fiscal_position, customer)
            )
            for index, line in enumerate(lines, start=1)
        ]
        payments = self._icgmotor_parse_payments(item, config, customer)

        order = self.create(
            {
                "name": "/",
                "session_id": session.id,
                "user_id": self.env.uid,
                "partner_id": invoice_partner.id,
                "date_order": self._icgmotor_parse_date(item),
                "to_invoice": True,
                # l10n_es_pos decide con esta marca si la factura es simplificada
                "is_l10n_es_simplified_invoice": not customer,
                "fiscal_position_id": fiscal_position.id,
                # Solo informativa (los precios llegan de GESTOOL), pero el TPV
                # convencional exige tarifa en todos los pedidos.
                "pricelist_id": self._icgmotor_get_pricelist(config).id,
                "lines": line_commands,
                "amount_tax": 0.0,
                "amount_total": 0.0,
                "amount_paid": 0.0,
                "amount_return": 0.0,
                "icgmotor_external_ref": ref,
                "general_customer_note": get_str(item, "observaciones", allow_empty=True)
                if "observaciones" in item
                else False,
            }
        )
        order._compute_prices()
        warnings += order._icgmotor_add_payments(payments)
        order._compute_prices()

        # Cierre estándar de un pedido pagado del TPV (como _process_saved_order)
        order.action_pos_order_paid()
        order._create_order_picking()
        order._compute_total_cost_in_real_time()
        # Sin PDF: renderizarlo costaba ~4 s por ticket (un lote de 27 tardó
        # 111 s, al borde del límite de 120 s). Odoo lo genera al imprimir o
        # enviar la factura.
        order.with_context(generate_pdf=False)._generate_pos_order_invoice()

        if "total" in item:
            expected = get_float(item, "total")
            if float_compare(
                order.amount_total, expected, precision_rounding=order.currency_id.rounding
            ):
                warnings.append(
                    f"El total de Odoo ({order.amount_total:.2f}) no coincide con "
                    f"el enviado ({expected:.2f})."
                )
        return order, "creado", warnings

    @api.model
    def _icgmotor_get_pricelist(self, config):
        """Tarifa del TPV o, si no tiene, la tarifa por defecto (la primera)."""
        return config.pricelist_id or self.env["product.pricelist"].search(
            [("company_id", "in", (config.company_id.id, False))],
            order="sequence, id",
            limit=1,
        )

    @api.model
    def _icgmotor_find_customer(self, item):
        """Cliente por referencia de contacto (exacta o con prefijo 'C').

        Sin cliente, o si no se encuentra, la venta se factura como
        simplificada (con aviso en el segundo caso).

        :returns: ``(partner, aviso)``
        """
        Partner = self.env["res.partner"]
        code = get_str(item, "cliente", allow_empty=True) if "cliente" in item else False
        if not code:
            return Partner, None
        for ref in (code, f"C{code}"):
            partners = Partner.search([("ref", "=", ref)], limit=2)
            if len(partners) > 1:
                return Partner, (
                    f"Hay varios contactos con la referencia '{ref}': se emite "
                    "factura simplificada sin cliente."
                )
            if partners:
                return partners, None
        return Partner, (
            f"No existe ningún contacto con referencia '{code}' (ni 'C{code}'): "
            "se emite factura simplificada sin cliente."
        )

    @api.model
    def _icgmotor_parse_date(self, item):
        """``fecha`` en hora local del usuario (``AAAA-MM-DD HH:MM:SS``) -> UTC."""
        if not item.get("fecha"):
            return fields.Datetime.now()
        try:
            local_dt = datetime.strptime(str(item["fecha"]).strip(), "%Y-%m-%d %H:%M:%S")
        except ValueError as e:
            raise UserError("'fecha' debe tener formato 'AAAA-MM-DD HH:MM:SS'.") from e
        tz = pytz.timezone(self.env.user.tz or "Europe/Madrid")
        return tz.localize(local_dt).astimezone(pytz.utc).replace(tzinfo=None)

    @api.model
    def _icgmotor_find_product(self, line, index):
        Product = self.env["product.product"].with_context(active_test=False)
        for key, fname in (("referencia", "default_code"), ("codigo_barras", "barcode")):
            value = line.get(key)
            if value in (None, ""):
                continue
            value = str(value).strip()
            products = Product.search([(fname, "=", value)], limit=2)
            if len(products) > 1:
                raise UserError(f"Línea {index}: hay varios artículos con {key} '{value}'.")
            if products:
                return products
            raise UserError(f"Línea {index}: no existe ningún artículo con {key} '{value}'.")
        raise UserError(f"Línea {index}: indica 'referencia' o 'codigo_barras'.")

    @api.model
    def _icgmotor_prepare_line(self, line, index, config, fiscal_position, customer):
        if not isinstance(line, dict):
            raise UserError(f"Línea {index}: debe ser un objeto JSON.")
        product = self._icgmotor_find_product(line, index)
        try:
            qty = get_float(line, "cantidad")
            price = get_float(line, "precio")
            discount = get_float(line, "descuento") if line.get("descuento") is not None else 0.0
        except UserError as e:
            raise UserError(f"Línea {index}: {e.args[0]}") from e
        if float_is_zero(qty, precision_digits=6):
            raise UserError(f"Línea {index}: la cantidad no puede ser 0.")
        if not 0.0 <= discount <= 100.0:
            raise UserError(f"Línea {index}: 'descuento' debe estar entre 0 y 100.")

        company = config.company_id
        if line.get("porcentaje_iva") is not None:
            tax_ids = self.env["product.template"]._icgmotor_get_sale_tax_ids(
                line["porcentaje_iva"],
                product.type,
                self.env["product.template"],
            )
            taxes = self.env["account.tax"].browse(tax_ids)
        else:
            taxes = product.taxes_id._filter_taxes_by_company(company)
        taxes_after_fpos = fiscal_position.map_tax(taxes)

        # El precio llega con IVA: se calcula la base hacia atrás.
        factor = 1.0 - discount / 100.0
        tax_data = taxes_after_fpos.with_context(force_price_include=True).compute_all(
            price * factor,
            currency=config.currency_id,
            quantity=qty,
            product=product,
            partner=customer or False,
        )
        # pos.order.line.price_unit se interpreta según price_include del
        # impuesto; se guarda sin redondear (digits=0) para que el total cuadre.
        price_included = bool(taxes_after_fpos) and all(
            t.price_include for t in taxes_after_fpos
        )
        if factor:
            amount = tax_data["total_included" if price_included else "total_excluded"]
            price_unit = amount / (qty * factor)
        else:  # descuento del 100 %
            unit_data = taxes_after_fpos.with_context(force_price_include=True).compute_all(
                price, currency=config.currency_id, product=product
            )
            price_unit = unit_data["total_included" if price_included else "total_excluded"]

        return {
            "product_id": product.id,
            "full_product_name": get_str(line, "descripcion")
            if line.get("descripcion")
            else product.display_name,
            "qty": qty,
            "price_unit": price_unit,
            "discount": discount,
            "tax_ids": [Command.set(taxes.ids)],
            "price_subtotal": tax_data["total_excluded"],
            "price_subtotal_incl": tax_data["total_included"],
        }

    @api.model
    def _icgmotor_payment_kind_names(self):
        """Valores genéricos de ``forma_pago`` aceptados (ampliable por herencia)."""
        return list(PAYMENT_KINDS)

    @api.model
    def _icgmotor_find_payment_method(self, methods, kind):
        """Método de pago del TPV (``methods``) que corresponde a ``forma_pago``.

        Punto de extensión: los módulos que añaden métodos de pago especiales
        lo heredan para que no se confundan con los genéricos.
        """
        if kind.lower() in PAYMENT_KINDS:
            return methods.filtered(lambda m: m.type == PAYMENT_KINDS[kind.lower()])[:1]
        return methods.filtered(lambda m: m.name.lower() == kind.lower())[:1]

    @api.model
    def _icgmotor_parse_payments(self, item, config, customer):
        payments = item.get("pagos")
        if not isinstance(payments, list) or not payments:
            raise UserError("El campo 'pagos' debe ser una lista no vacía.")
        methods = config.payment_method_ids
        result = []
        for index, payment in enumerate(payments, start=1):
            if not isinstance(payment, dict):
                raise UserError(f"Pago {index}: debe ser un objeto JSON.")
            kind = get_str(payment, "forma_pago", required=True)
            try:
                amount = get_float(payment, "importe")
            except UserError as e:
                raise UserError(f"Pago {index}: {e.args[0]}") from e
            if float_is_zero(amount, precision_rounding=config.currency_id.rounding):
                raise UserError(f"Pago {index}: el importe no puede ser 0.")
            method = self._icgmotor_find_payment_method(methods, kind)
            if not method:
                names = ", ".join(self._icgmotor_payment_kind_names() + methods.mapped("name"))
                raise UserError(
                    f"Pago {index}: forma de pago '{kind}' no disponible en el TPV "
                    f"(valores válidos: {names})."
                )
            if method.type == "pay_later" and not customer:
                raise UserError(
                    f"Pago {index}: el pago a cuenta de cliente requiere un 'cliente' válido."
                )
            result.append((method, amount))
        return result

    def _icgmotor_add_payments(self, payments):
        """Añade los pagos y cuadra con el total de Odoo.

        * Diferencia de hasta ``ROUNDING_TOLERANCE``: se ajusta el último pago
          (aviso).
        * Exceso pagado con efectivo: se registra el cambio como pago negativo
          en efectivo (igual que hace el TPV).
        * Cualquier otra diferencia: error.

        :returns: lista de avisos.
        """
        self.ensure_one()
        currency = self.currency_id
        warnings = []
        paid = sum(amount for _method, amount in payments)
        diff = currency.round(self.amount_total - paid)
        if diff and abs(diff) <= ROUNDING_TOLERANCE:
            method, amount = payments[-1]
            payments[-1] = (method, amount + diff)
            warnings.append(
                f"Ajuste de redondeo de {diff:+.2f} en el pago '{method.name}' "
                f"(total Odoo {self.amount_total:.2f}, pagado {paid:.2f})."
            )
            diff = 0.0
        cash_method = next((m for m, _a in payments if m.type == "cash"), None)
        # Solo en ventas (total positivo) pagadas de más con efectivo hay cambio.
        if diff and not (diff < 0 and self.amount_total > 0 and cash_method):
            raise UserError(
                f"Los pagos ({paid:.2f}) no cuadran con el total del pedido "
                f"calculado por Odoo ({self.amount_total:.2f})."
            )
        for method, amount in payments:
            self.add_payment(self._icgmotor_payment_vals(method, amount))
        if diff:
            self.add_payment(
                self._icgmotor_payment_vals(cash_method, diff, is_change=True)
            )
        return warnings

    def _icgmotor_payment_vals(self, method, amount, is_change=False):
        return {
            "pos_order_id": self.id,
            "payment_method_id": method.id,
            "amount": amount,
            "payment_date": self.date_order,
            "is_change": is_change,
        }

    @api.model
    def _get_valid_session(self, order):
        """Los pedidos del TPV de una sesión ya cerrada nunca van a la 000."""
        session = super()._get_valid_session(order)
        if not session.icgmotor_gestool:
            return session
        other = self.env["pos.session"].search(
            [
                ("state", "=", "opened"),
                ("config_id", "=", session.config_id.id),
                ("icgmotor_gestool", "=", False),
            ],
            limit=1,
        )
        if other:
            return other
        raise UserError(
            "No hay ninguna sesión abierta para registrar el pedido. Abre una "
            "sesión nueva del TPV."
        )

    # -------------------------------------------------------------------------
    # Factura (diario GESTOOL)
    # -------------------------------------------------------------------------

    def _prepare_invoice_vals(self):
        """Las facturas de los tickets de GESTOOL van a su propio diario."""
        vals = super()._prepare_invoice_vals()
        if self.icgmotor_external_ref and self.config_id.icgmotor_journal_id:
            vals["journal_id"] = self.config_id.icgmotor_journal_id.id
        return vals

    # -------------------------------------------------------------------------
    # Lectura
    # -------------------------------------------------------------------------

    def _icgmotor_api_to_dict(self):
        self.ensure_one()
        simplified = self.env.ref("l10n_es.partner_simplified")
        return {
            "id": self.id,
            "referencia_externa": self.icgmotor_external_ref or None,
            "pedido": self.name,
            "fecha": fields.Datetime.to_string(self.date_order),
            "estado": self.state,
            "cliente": (self.partner_id.ref or None)
            if self.partner_id != simplified
            else None,
            "total": self.amount_total,
            "impuestos": self.amount_tax,
            "pagado": self.amount_paid,
            "factura": self.account_move.name or None,
            "factura_simplificada": bool(self.account_move.l10n_es_is_simplified)
            if self.account_move
            else None,
            "punto_venta": self.config_id.name,
            "sesion": self.session_id.name,
        }
