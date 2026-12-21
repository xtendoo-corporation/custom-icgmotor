# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
"""Resultados de las consultas a Andel lanzadas desde la ficha de producto.

Cada pestaña de la ficha muestra la última consulta de su operación; al
volver a consultar se sustituyen las filas anteriores de esa operación.
"""

from odoo import fields, models


class AndelProductMixin(models.AbstractModel):
    _name = "andel.product.result.mixin"
    _description = "Resultado de consulta Andel en producto"

    product_tmpl_id = fields.Many2one(
        "product.template",
        string="Producto consultado",
        required=True,
        index=True,
        ondelete="cascade",
    )
    fecha_consulta = fields.Datetime(
        string="Consultado el", default=fields.Datetime.now, readonly=True
    )


class AndelProductArticle(models.Model):
    _name = "andel.product.article"
    _inherit = "andel.product.result.mixin"
    _description = "Artículo Andel consultado desde un producto"
    _order = "op, sequence, id"

    op = fields.Integer(string="Operación", required=True, help="51, 52, 53 o 54.")
    sequence = fields.Integer()
    match_tmpl_id = fields.Many2one(
        "product.template",
        string="Producto Odoo",
        help="Producto de Odoo cuya referencia interna es el código interno "
        "de Andel del artículo.",
    )
    es_este_producto = fields.Boolean(string="Este producto")
    cod_interno = fields.Integer(string="Código interno")
    ref_prov = fields.Char(string="Ref. proveedor")
    ref_andel = fields.Char(string="Ref. Andel")
    descripcion = fields.Char(string="Descripción")
    marca = fields.Char()
    prov_pref = fields.Integer(string="Prov. pref.")
    stock_sev = fields.Float(string="Sevilla")
    stock_mlg = fields.Float(string="Málaga")
    stock_mad = fields.Float(string="Madrid")
    stock_bcn = fields.Float(string="Barcelona")
    stock_total = fields.Float(string="Stock total")
    precio = fields.Float(digits="Product Price")
    descuento = fields.Float(string="Dto. (%)", digits="Discount")
    precio_neto = fields.Float(string="Neto", digits="Product Price")

    def action_open_product(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "product.template",
            "res_id": self.match_tmpl_id.id,
            "view_mode": "form",
            "target": "current",
        }


class AndelProductFamily(models.Model):
    _name = "andel.product.family"
    _inherit = "andel.product.result.mixin"
    _description = "Marca y familia Andel consultada desde un producto"
    _order = "marca, fam1, fam2, fam3, fam4, id"

    marca = fields.Char()
    fam1 = fields.Char(string="Familia 1")
    fam1_desc = fields.Char(string="Descripción familia 1")
    fam2 = fields.Char(string="Familia 2")
    fam2_desc = fields.Char(string="Descripción familia 2")
    fam3 = fields.Char(string="Familia 3")
    fam3_desc = fields.Char(string="Descripción familia 3")
    fam4 = fields.Char(string="Familia 4")
    fam4_desc = fields.Char(string="Descripción familia 4")
    codigo = fields.Char(
        string="Código familia",
        help="Niveles de familia unidos con '.', como los códigos de familia "
        "que envía GESTOOL.",
    )
    es_familia_producto = fields.Boolean(
        string="Familia del producto",
        help="Coincide con la familia (categoría) del producto en Odoo.",
    )


class AndelProductTariff(models.Model):
    _name = "andel.product.tariff"
    _inherit = "andel.product.result.mixin"
    _description = "Línea de tarifa Andel del producto"
    _order = "fecha_vigor desc, id_tarifa, id"

    id_tarifa = fields.Integer(string="Tarifa")
    tarifa = fields.Char(string="Nombre tarifa")
    cod_interno = fields.Integer(string="Código interno")
    descripcion = fields.Char(string="Descripción")
    ref_prov = fields.Char(string="Ref. proveedor")
    ref_andel = fields.Char(string="Ref. Andel")
    ean13 = fields.Char(string="EAN13")
    marca = fields.Char()
    familia1 = fields.Char(string="Familia 1")
    familia2 = fields.Char(string="Familia 2")
    familia3 = fields.Char(string="Familia 3")
    familia4 = fields.Char(string="Familia 4")
    estado = fields.Char(help="Estado de la línea en la tarifa ('', 'E' o 'N').")
    lote = fields.Float()
    litros_sigaus = fields.Float(string="Litros SIGAUS")
    fecha_vigor = fields.Date(string="En vigor desde")
    precio = fields.Float(digits="Product Price")
    descuento = fields.Float(string="Dto. (%)", digits="Discount")
    precio_neto = fields.Float(string="Neto", digits="Product Price")
    precio_anterior = fields.Float(string="Precio anterior", digits="Product Price")
    descuento_anterior = fields.Float(string="Dto. anterior (%)", digits="Discount")
    ref_casco = fields.Char(string="Ref. casco")
    neto_casco = fields.Float(string="Neto casco", digits="Product Price")
    prov_pref = fields.Integer(string="Prov. pref.")
    sustituye_a = fields.Char(string="Sustituye a")
    sustituido_por = fields.Char(string="Sustituido por")
