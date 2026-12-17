# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
from odoo import api, fields, models
from odoo.exceptions import UserError

from .andel_api import is_transport_error, to_int

# Máximo de productos por consulta (una llamada a Andel por producto).
MAX_PRODUCTS_PER_CHECK = 200


class ProductTemplate(models.Model):
    _inherit = "product.template"

    andel_cod_interno = fields.Integer(
        string="Código interno Andel",
        compute="_compute_andel_cod_interno",
        help="Se obtiene de la referencia interna (sin ceros a la izquierda).",
    )
    andel_estado = fields.Selection(
        selection=[
            ("encontrado", "Encontrado"),
            ("no_encontrado", "No encontrado en Andel"),
            ("error", "Error"),
        ],
        string="Estado consulta Andel",
        readonly=True,
        copy=False,
    )
    andel_error = fields.Char(string="Error Andel", readonly=True, copy=False)
    andel_fecha_consulta = fields.Datetime(
        string="Última consulta Andel", readonly=True, copy=False
    )
    andel_ref_prov = fields.Char(string="Ref. proveedor (Andel)", readonly=True, copy=False)
    andel_ref_andel = fields.Char(string="Ref. Andel", readonly=True, copy=False)
    andel_descripcion = fields.Char(string="Descripción Andel", readonly=True, copy=False)
    andel_marca = fields.Char(string="Marca (Andel)", readonly=True, copy=False)
    andel_prov_pref = fields.Integer(
        string="Proveedor preferente (Andel)", readonly=True, copy=False
    )
    andel_stock_sev = fields.Float(string="Stock Sevilla", readonly=True, copy=False)
    andel_stock_mlg = fields.Float(string="Stock Málaga", readonly=True, copy=False)
    andel_stock_mad = fields.Float(string="Stock Madrid", readonly=True, copy=False)
    andel_stock_bcn = fields.Float(string="Stock Barcelona", readonly=True, copy=False)
    andel_stock_total = fields.Float(string="Stock Andel", readonly=True, copy=False)
    andel_precio = fields.Float(
        string="Precio Andel", digits="Product Price", readonly=True, copy=False
    )
    andel_descuento = fields.Float(
        string="Dto. Andel (%)", digits="Discount", readonly=True, copy=False
    )
    andel_precio_neto = fields.Float(
        string="Neto Andel", digits="Product Price", readonly=True, copy=False
    )

    @api.depends("default_code")
    def _compute_andel_cod_interno(self):
        for product in self:
            code = (product.default_code or "").strip()
            product.andel_cod_interno = to_int(code) if code.isdigit() else 0

    def action_andel_check(self):
        """Consulta en Andel (op 50) el stock y precio de los productos.

        El resultado se guarda en el producto. Si Andel deja de responder a
        mitad, se conserva lo ya consultado y se avisa.
        """
        if len(self) > MAX_PRODUCTS_PER_CHECK:
            raise UserError(
                f"Se pueden consultar como máximo {MAX_PRODUCTS_PER_CHECK} "
                f"productos a la vez (has seleccionado {len(self)})."
            )
        Api = self.env["andel.api"]
        without_code = self.filtered(lambda p: not p.andel_cod_interno)
        counts = {"encontrado": 0, "no_encontrado": 0, "error": 0}
        interrupted = None
        for product in self - without_code:
            code = product.andel_cod_interno
            try:
                articles = Api.andel_article_by_id(code)
            except UserError as exc:
                if is_transport_error(exc):
                    if not any(counts.values()):
                        raise
                    interrupted = exc.args[0]
                    break
                product.sudo().write(
                    {
                        "andel_estado": "error",
                        "andel_error": exc.args[0],
                        "andel_fecha_consulta": fields.Datetime.now(),
                    }
                )
                counts["error"] += 1
                continue
            article = next(
                (a for a in articles if a["cod_interno"] == code),
                articles[0] if articles else None,
            )
            vals = Api._andel_product_vals(article)
            product.sudo().write(vals)
            counts[vals["andel_estado"]] += 1
        return self._andel_check_notification(counts, len(without_code), interrupted)

    def _andel_check_notification(self, counts, without_code, interrupted):
        parts = [f"{counts['encontrado']} encontrado(s)"]
        if counts["no_encontrado"]:
            parts.append(f"{counts['no_encontrado']} no encontrado(s) en Andel")
        if counts["error"]:
            parts.append(f"{counts['error']} con error")
        if without_code:
            parts.append(
                f"{without_code} sin código interno Andel (referencia interna no numérica)"
            )
        message = ", ".join(parts) + "."
        if interrupted:
            message += f" Consulta interrumpida: {interrupted}"
        warning = interrupted or counts["error"] or without_code or counts["no_encontrado"]
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": "Consulta a Andel",
                "message": message,
                "type": "warning" if warning else "success",
                "sticky": bool(interrupted),
                "next": {"type": "ir.actions.client", "tag": "soft_reload"},
            },
        }
