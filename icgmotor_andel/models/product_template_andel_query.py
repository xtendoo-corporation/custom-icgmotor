# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
"""Pestañas de la ficha de producto con cada consulta de la API de Andel.

Los datos de cada consulta (referencia, proveedor, filtros…) son campos no
guardados que se rellenan con lo que ya se sabe del producto y el usuario
puede cambiar; el botón de la pestaña los envía en el contexto.
"""

from datetime import date

from odoo import api, fields, models
from odoo.exceptions import UserError

from .andel_api import parse_prov_ref_list

# Campos de entrada de las pestañas: no se guardan en el producto.
QUERY_FIELDS = {
    "andel_q51_num_prov",
    "andel_q51_refer",
    "andel_q52_lista",
    "andel_q53_refer",
    "andel_q54_num_prov",
    "andel_q54_refer",
    "andel_q55_marca",
    "andel_q55_fam1",
    "andel_q55_fam2",
    "andel_q60_tarifa",
}

# Tarifas que se descargan como máximo al buscar el producto sin indicar
# la tarifa (cada una son ~1 MB y ~1 s).
MAX_AUTO_TARIFFS = 5


class ProductTemplate(models.Model):
    _inherit = "product.template"

    # --- Datos de cada consulta (no guardados) -------------------------
    andel_q51_num_prov = fields.Integer(
        string="Nº proveedor Andel",
        compute="_compute_andel_query_defaults",
        readonly=False,
        help="Por defecto, el proveedor preferente que devolvió Andel.",
    )
    andel_q51_refer = fields.Char(
        string="Ref. para proveedor Andel",
        compute="_compute_andel_query_defaults",
        readonly=False,
    )
    andel_q52_lista = fields.Text(
        string="Lista proveedor;referencia",
        compute="_compute_andel_query_defaults",
        readonly=False,
        help="Una línea por artículo: número de proveedor en Andel y "
        "referencia, separados por ';'. Ej.: 418;LS867B",
    )
    andel_q53_refer = fields.Char(
        string="Referencia a buscar en Andel",
        compute="_compute_andel_query_defaults",
        readonly=False,
    )
    andel_q54_num_prov = fields.Integer(
        string="Nº proveedor TecDoc",
        compute="_compute_andel_query_defaults",
        readonly=False,
        help="Número de la marca en TecDoc (no es el mismo que en Andel).",
    )
    andel_q54_refer = fields.Char(
        string="Ref. para TecDoc",
        compute="_compute_andel_query_defaults",
        readonly=False,
    )
    andel_q55_marca = fields.Char(
        string="Filtro marca Andel",
        compute="_compute_andel_query_defaults",
        readonly=False,
    )
    andel_q55_fam1 = fields.Char(
        string="Filtro familia 1 Andel",
        compute="_compute_andel_query_defaults",
        readonly=False,
    )
    andel_q55_fam2 = fields.Char(
        string="Filtro familia 2 Andel",
        compute="_compute_andel_query_defaults",
        readonly=False,
    )
    andel_q60_tarifa = fields.Integer(
        string="Nº tarifa",
        compute="_compute_andel_query_defaults",
        readonly=False,
        help="Vacío: se buscan las tarifas de la familia del producto.",
    )

    # --- Resultados de la última consulta de cada pestaña --------------
    andel_result_51_ids = fields.One2many(
        "andel.product.article",
        "product_tmpl_id",
        domain=[("op", "=", 51)],
        string="Resultado proveedor + referencia",
        readonly=True,
    )
    andel_result_52_ids = fields.One2many(
        "andel.product.article",
        "product_tmpl_id",
        domain=[("op", "=", 52)],
        string="Resultado lista",
        readonly=True,
    )
    andel_result_53_ids = fields.One2many(
        "andel.product.article",
        "product_tmpl_id",
        domain=[("op", "=", 53)],
        string="Resultado referencia",
        readonly=True,
    )
    andel_result_54_ids = fields.One2many(
        "andel.product.article",
        "product_tmpl_id",
        domain=[("op", "=", 54)],
        string="Resultado TecDoc",
        readonly=True,
    )
    andel_family_ids = fields.One2many(
        "andel.product.family",
        "product_tmpl_id",
        string="Marcas y familias",
        readonly=True,
    )
    andel_tariff_ids = fields.One2many(
        "andel.product.tariff",
        "product_tmpl_id",
        string="Tarifas Andel",
        readonly=True,
    )

    @api.depends(
        "andel_prov_pref", "andel_ref_prov", "andel_ref_andel", "andel_marca", "categ_id"
    )
    def _compute_andel_query_defaults(self):
        for product in self:
            reference = product.andel_ref_prov or product.andel_ref_andel or ""
            families = product._andel_category_families()
            product.andel_q51_num_prov = product.andel_prov_pref
            product.andel_q51_refer = product.andel_ref_prov
            product.andel_q52_lista = (
                f"{product.andel_prov_pref};{product.andel_ref_prov}"
                if product.andel_prov_pref and product.andel_ref_prov
                else False
            )
            product.andel_q53_refer = reference
            product.andel_q54_num_prov = 0
            product.andel_q54_refer = product.andel_ref_prov
            product.andel_q55_marca = product.andel_marca
            product.andel_q55_fam1 = families[0] if families else False
            product.andel_q55_fam2 = False
            product.andel_q60_tarifa = 0

    def write(self, vals):
        # Los datos de las pestañas sólo viajan al botón por contexto: no se
        # escriben (y así un usuario sin permiso para modificar productos
        # puede cambiarlos y consultar).
        if any(key in QUERY_FIELDS for key in vals):
            vals = {k: v for k, v in vals.items() if k not in QUERY_FIELDS}
            if not vals:
                return True
        return super().write(vals)

    # ------------------------------------------------------------------
    # Utilidades
    # ------------------------------------------------------------------
    def _andel_category_families(self):
        """Niveles de familia Andel según la categoría del producto.

        Las categorías creadas desde GESTOOL tienen como código las familias
        de Andel unidas con '.' (p. ej. 'AND.APAS.1').
        """
        category = self.categ_id
        if not category or "external_code" not in category._fields:
            return []
        return [part for part in (category.external_code or "").split(".") if part]

    def _andel_param(self, key, default=None):
        """Dato de la consulta: el del formulario (contexto) o ``default``."""
        context = self.env.context
        value = context[key] if key in context else default
        return value.strip() if isinstance(value, str) else value

    def _andel_ensure_article_data(self):
        """Si aún no se ha consultado el artículo por código interno, lo hace
        para conocer su referencia, proveedor y marca en Andel."""
        if self.andel_estado != "encontrado" and self.andel_cod_interno:
            self.action_andel_check()

    def _andel_result_notification(self, message, warning=False):
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": "Consulta a Andel",
                "message": message,
                "type": "warning" if warning else "success",
                # Cerrar recarga el producto sin perder la pestaña abierta.
                "next": {"type": "ir.actions.act_window_close"},
            },
        }

    def _andel_save_articles(self, op, articles):
        Api = self.env["andel.api"]
        products = Api._andel_store_articles(articles)
        self._andel_article_results(op).sudo().unlink()
        self.env["andel.product.article"].sudo().create(
            [
                {
                    **article,
                    "product_tmpl_id": self.id,
                    "op": op,
                    "sequence": sequence,
                    "match_tmpl_id": products.get(article["cod_interno"], self.browse()).id,
                    "es_este_producto": products.get(article["cod_interno"]) == self,
                }
                for sequence, article in enumerate(articles)
            ]
        )
        if not articles:
            return self._andel_result_notification(
                "Andel no ha devuelto ningún artículo.", warning=True
            )
        return self._andel_result_notification(
            f"{len(articles)} artículo(s) en Andel, {len(products)} en Odoo."
        )

    def _andel_article_results(self, op):
        return self.env["andel.product.article"].search(
            [("product_tmpl_id", "=", self.id), ("op", "=", op)]
        )

    # ------------------------------------------------------------------
    # Botones de las pestañas
    # ------------------------------------------------------------------
    def action_andel_query_51(self):
        """op 51: proveedor Andel + referencia."""
        self.ensure_one()
        self._andel_ensure_article_data()
        num_prov = self._andel_param("andel_num_prov") or self.andel_prov_pref
        refer = self._andel_param("andel_refer") or self.andel_ref_prov
        if not num_prov or not refer:
            raise UserError("Indica el número de proveedor en Andel y la referencia.")
        articles = self.env["andel.api"].andel_articles_by_ref_prov(num_prov, refer)
        return self._andel_save_articles(51, articles)

    def action_andel_query_52(self):
        """op 52: lista de parejas proveedor Andel + referencia."""
        self.ensure_one()
        self._andel_ensure_article_data()
        raw = self._andel_param("andel_lista")
        if not raw and self.andel_prov_pref and self.andel_ref_prov:
            raw = f"{self.andel_prov_pref};{self.andel_ref_prov}"
        articles = self.env["andel.api"].andel_articles_by_ref_prov_list(
            parse_prov_ref_list(raw)
        )
        return self._andel_save_articles(52, articles)

    def action_andel_query_53(self):
        """op 53: referencia en todas las marcas."""
        self.ensure_one()
        self._andel_ensure_article_data()
        refer = self._andel_param("andel_refer") or self.andel_ref_prov or self.andel_ref_andel
        if not refer:
            raise UserError("Indica la referencia.")
        articles = self.env["andel.api"].andel_articles_by_ref(refer)
        return self._andel_save_articles(53, articles)

    def action_andel_query_54(self):
        """op 54: proveedor TecDoc + referencia."""
        self.ensure_one()
        self._andel_ensure_article_data()
        num_prov = self._andel_param("andel_num_prov")
        refer = self._andel_param("andel_refer") or self.andel_ref_prov
        if not num_prov or not refer:
            raise UserError(
                "Indica el número de proveedor en TecDoc y la referencia. "
                "El número de TecDoc no es el mismo que el de Andel."
            )
        articles = self.env["andel.api"].andel_articles_by_tecdoc(num_prov, refer)
        return self._andel_save_articles(54, articles)

    def action_andel_query_55(self):
        """op 55: marcas y familias de Andel (filtros opcionales)."""
        self.ensure_one()
        self._andel_ensure_article_data()
        families = self._andel_category_families()
        marca = self._andel_param("andel_marca", self.andel_marca) or ""
        fam1 = self._andel_param("andel_fam1", families[0] if families else "") or ""
        fam2 = self._andel_param("andel_fam2", "") or ""
        rows = self.env["andel.api"].andel_brands_families(marca, fam1, fam2)
        own_code = ".".join(families)
        self.sudo().andel_family_ids.unlink()
        self.env["andel.product.family"].sudo().create(
            [
                {
                    **row,
                    "product_tmpl_id": self.id,
                    "codigo": code,
                    "es_familia_producto": bool(own_code) and code == own_code,
                }
                for row in rows
                for code in [
                    ".".join(row[f"fam{n}"] for n in range(1, 5) if row[f"fam{n}"])
                ]
            ]
        )
        if not rows:
            return self._andel_result_notification(
                "Andel no ha devuelto ninguna marca/familia con esos filtros.",
                warning=True,
            )
        return self._andel_result_notification(f"{len(rows)} marca(s)/familia(s).")

    def action_andel_query_60(self):
        """op 60: precio del producto en las tarifas de Andel.

        Con nº de tarifa se busca sólo en esa; si no, en las tarifas de la
        familia del producto (las de su categoría o, si no tiene, las de su
        marca en Andel).
        """
        self.ensure_one()
        if not self.andel_cod_interno:
            raise UserError(
                "La referencia interna no es numérica: no se puede buscar el "
                "producto en las tarifas de Andel."
            )
        self._andel_ensure_article_data()
        Api = self.env["andel.api"]
        tariffs = Api.andel_tariffs()
        names = {t["id_tarifa"]: t["descripcion"] for t in tariffs}
        id_tarifa = self._andel_param("andel_tarifa")
        if id_tarifa:
            if id_tarifa not in names:
                raise UserError(f"Andel no tiene ninguna tarifa con el número {id_tarifa}.")
            candidates = [id_tarifa]
        else:
            candidates = self._andel_candidate_tariffs(tariffs)
            if not candidates:
                raise UserError(
                    "No se sabe en qué tarifa de Andel está el producto: su "
                    "categoría no tiene código de familia de Andel y no se ha "
                    "encontrado su marca. Indica el número de tarifa."
                )
        found = []
        for tariff_id in candidates:
            for raw in Api.andel_tariff_lines(tariff_id):
                if str(raw.get("codInterno") or "").strip().lstrip("0") == str(
                    self.andel_cod_interno
                ):
                    found.append(
                        {
                            **Api._andel_parse_tariff_line(raw),
                            "id_tarifa": tariff_id,
                            "tarifa": names.get(tariff_id, ""),
                            "product_tmpl_id": self.id,
                        }
                    )
        self.sudo().andel_tariff_ids.unlink()
        self.env["andel.product.tariff"].sudo().create(found)
        searched = ", ".join(f"{t} {names.get(t, '')}".strip() for t in candidates)
        if not found:
            message = f"El producto no aparece en la(s) tarifa(s): {searched}."
            if self.andel_estado == "no_encontrado":
                message += " Andel ya no tiene este artículo."
            elif "EXTINGUID" in (self.andel_descripcion or "").upper():
                message += " Andel lo tiene como extinguido."
            return self._andel_result_notification(message, warning=True)
        return self._andel_result_notification(
            f"Encontrado en {len(found)} tarifa(s). Revisadas: {searched}."
        )

    def _andel_candidate_tariffs(self, tariffs):
        """Tarifas cuya familia coincide con la del producto, las más
        recientes primero (como mucho ``MAX_AUTO_TARIFFS``)."""
        families = self._andel_category_families()
        if families:
            pairs = {(families[0], families[1] if len(families) > 1 else "")}
        elif self.andel_marca:
            rows = self.env["andel.api"].andel_brands_families(self.andel_marca)
            pairs = {(r["fam1"], r["fam2"]) for r in rows if r["fam1"]}
        else:
            pairs = set()
        if not pairs:
            return []
        exact, generic = [], []
        for tariff in tariffs:
            for fam1, fam2 in pairs:
                if tariff["familia1"] != fam1:
                    continue
                if tariff["familia2"] and tariff["familia2"] == fam2:
                    exact.append(tariff)
                    break
                if not tariff["familia2"]:
                    generic.append(tariff)
                    break

        def recent_first(rows):
            return sorted(rows, key=lambda t: t["fecha_vigor"] or date.min, reverse=True)

        ordered = recent_first(exact) + recent_first(generic)
        return [t["id_tarifa"] for t in ordered][:MAX_AUTO_TARIFFS]
