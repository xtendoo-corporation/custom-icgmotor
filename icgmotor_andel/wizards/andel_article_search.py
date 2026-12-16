# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
import re

from odoo import fields, models
from odoo.exceptions import UserError

SEARCH_TYPES = [
    ("cod_interno", "Código interno Andel"),
    ("referencia", "Referencia (todas las marcas)"),
    ("proveedor_andel", "Proveedor Andel + referencia"),
    ("tecdoc", "Proveedor TecDoc + referencia"),
    ("lista", "Lista proveedor Andel + referencia"),
]

MAX_LIST_ITEMS = 100


class AndelArticleSearch(models.TransientModel):
    _name = "andel.article.search"
    _description = "Consulta de artículos en Andel"

    search_type = fields.Selection(
        SEARCH_TYPES, string="Buscar por", required=True, default="referencia"
    )
    cod_interno = fields.Integer(string="Código interno")
    referencia = fields.Char()
    num_prov = fields.Integer(
        string="Nº proveedor",
        help="Número del proveedor (marca) en Andel o en TecDoc, según el tipo "
        "de búsqueda.",
    )
    lista = fields.Text(
        help="Una línea por artículo: número de proveedor en Andel y referencia, "
        "separados por ';', ',', tabulador o espacio. Ej.: 418;LS867B",
    )
    line_ids = fields.One2many(
        "andel.article.search.line", "search_id", string="Resultados", readonly=True
    )
    result_message = fields.Char(string="Resultado", readonly=True)

    def action_search(self):
        self.ensure_one()
        Api = self.env["andel.api"]
        search_type = self.search_type
        if search_type == "cod_interno":
            if self.cod_interno <= 0:
                raise UserError("Indica el código interno de Andel.")
            articles = Api.andel_article_by_id(self.cod_interno)
        elif search_type == "referencia":
            articles = Api.andel_articles_by_ref(self._required_reference())
        elif search_type in ("proveedor_andel", "tecdoc"):
            reference = self._required_reference()
            if self.num_prov <= 0:
                raise UserError("Indica el número de proveedor.")
            method = (
                Api.andel_articles_by_ref_prov
                if search_type == "proveedor_andel"
                else Api.andel_articles_by_tecdoc
            )
            articles = method(self.num_prov, reference)
        else:
            articles = Api.andel_articles_by_ref_prov_list(self._parse_list())

        products = Api._andel_find_products([a["cod_interno"] for a in articles])
        # El resultado también queda como última consulta en el producto.
        for article in articles:
            product = products.get(article["cod_interno"])
            if product:
                product.sudo().write(Api._andel_product_vals(article))
        self.line_ids = [fields.Command.clear()] + [
            fields.Command.create(
                {
                    **article,
                    "product_tmpl_id": products.get(article["cod_interno"], False)
                    and products[article["cod_interno"]].id,
                }
            )
            for article in articles
        ]
        self.result_message = (
            f"{len(articles)} artículo(s) en Andel, {len(products)} en Odoo."
            if articles
            else "Andel no ha devuelto ningún artículo."
        )

    def _required_reference(self):
        reference = (self.referencia or "").strip()
        if not reference:
            raise UserError("Indica la referencia.")
        return reference

    def _parse_list(self):
        items = []
        for number, raw in enumerate((self.lista or "").splitlines(), start=1):
            raw = raw.strip()
            if not raw:
                continue
            parts = re.split(r"[;,\t ]+", raw, maxsplit=1)
            if len(parts) != 2 or not parts[0].isdigit() or not parts[1].strip():
                raise UserError(
                    f"Línea {number} de la lista no válida: '{raw}'. "
                    "Formato: número de proveedor;referencia"
                )
            items.append((int(parts[0]), parts[1].strip()))
        if not items:
            raise UserError("La lista está vacía.")
        if len(items) > MAX_LIST_ITEMS:
            raise UserError(f"Como máximo {MAX_LIST_ITEMS} líneas por consulta.")
        return items


class AndelArticleSearchLine(models.TransientModel):
    _name = "andel.article.search.line"
    _description = "Resultado de consulta de artículos en Andel"

    search_id = fields.Many2one(
        "andel.article.search", required=True, ondelete="cascade"
    )
    product_tmpl_id = fields.Many2one("product.template", string="Producto Odoo")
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
            "res_id": self.product_tmpl_id.id,
            "view_mode": "form",
            "target": "current",
        }
