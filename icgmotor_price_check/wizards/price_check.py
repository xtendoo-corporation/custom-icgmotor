# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
"""Consulta de precios y cruces de un artículo para un cliente.

Para el artículo y cada uno de sus cruces (productos opcionales de venta o
del TPV) muestra:

* el precio de venta, el precio del cliente (su tarifa) y el precio en cada
  tarifa (lista de precios) de Odoo;
* el stock propio (en mano y disponible);
* el stock de Andel en cada uno de sus almacenes (consulta a la API, op 50).
"""

from odoo import api, fields, models
from odoo.exceptions import UserError

# Tarifas que se muestran como columnas en la rejilla de cruces. Si hay más,
# sus precios están en la pestaña "Precios por tarifa".
MAX_PRICELIST_COLUMNS = 8


class IcgmotorPriceCheck(models.TransientModel):
    _name = "icgmotor.price.check"
    _description = "Consulta de precios y cruces"

    partner_id = fields.Many2one("res.partner", string="Cliente", required=True)
    product_tmpl_id = fields.Many2one("product.template", string="Artículo", required=True)
    pricelist_id = fields.Many2one(
        "product.pricelist", string="Tarifa del cliente", readonly=True
    )
    state = fields.Selection(
        [("draft", "Pendiente"), ("done", "Consultado")], default="draft", readonly=True
    )
    andel_message = fields.Char(string="Andel", readonly=True)
    line_ids = fields.One2many(
        "icgmotor.price.check.line", "check_id", string="Artículo y cruces", readonly=True
    )
    price_ids = fields.One2many(
        "icgmotor.price.check.price", "check_id", string="Precios por tarifa", readonly=True
    )
    # Resumen del artículo consultado
    main_line_id = fields.Many2one("icgmotor.price.check.line", readonly=True)
    main_list_price = fields.Float(
        related="main_line_id.list_price", string="Precio de venta"
    )
    main_precio_cliente = fields.Float(
        related="main_line_id.precio_cliente", string="Precio cliente"
    )
    main_qty_available = fields.Float(
        related="main_line_id.qty_available", string="Stock en mano"
    )
    main_free_qty = fields.Float(related="main_line_id.free_qty", string="Stock disponible")
    main_andel_stock_total = fields.Float(
        related="main_line_id.andel_stock_total", string="Stock Andel"
    )
    cruces = fields.Integer(string="Cruces", readonly=True)

    # ------------------------------------------------------------------
    # Columnas de tarifa
    # ------------------------------------------------------------------
    @api.model
    def _price_check_pricelists(self):
        """Tarifas activas en el orden en que se muestran."""
        return self.env["product.pricelist"].search([], order="sequence, id")

    @api.model
    def _get_view_cache_key(self, view_id=None, view_type="form", **options):
        # Las cabeceras de las columnas son los nombres de las tarifas: la
        # vista en caché cambia cuando se crea, renombra o archiva una.
        key = super()._get_view_cache_key(view_id, view_type, **options)
        pricelists = self._price_check_pricelists()[:MAX_PRICELIST_COLUMNS]
        return key + (tuple((p.id, p.name) for p in pricelists),)

    @api.model
    def _get_view(self, view_id=None, view_type="form", **options):
        arch, view = super()._get_view(view_id, view_type, **options)
        if view_type == "form":
            pricelists = self._price_check_pricelists()[:MAX_PRICELIST_COLUMNS]
            for number in range(1, MAX_PRICELIST_COLUMNS + 1):
                for node in arch.xpath(
                    f"//field[@name='line_ids']//field[@name='precio_{number}']"
                ):
                    if number <= len(pricelists):
                        node.set("string", pricelists[number - 1].name)
                    else:
                        node.set("column_invisible", "1")
        return arch, view

    # ------------------------------------------------------------------
    # Consulta
    # ------------------------------------------------------------------
    def action_run(self):
        self.ensure_one()
        partner = self.partner_id.with_company(self.env.company)
        pricelist = partner.property_product_pricelist
        main = self.product_tmpl_id
        crosses = (main.optional_product_ids | main.pos_optional_product_ids) - main
        crosses = crosses.sorted(lambda p: (p.default_code or "", p.id))
        products = main | crosses

        andel_message = self._andel_refresh(products)
        pricelists = self._price_check_pricelists()

        self.line_ids.unlink()
        self.price_ids.unlink()
        line_vals = []
        price_vals = []
        for sequence, product in enumerate(products):
            variant = product.product_variant_id
            prices = [
                (pl, self._price(pl, variant)) for pl in pricelists
            ]
            vals = {
                "sequence": sequence,
                "es_principal": product == main,
                "product_tmpl_id": product.id,
                "default_code": product.default_code,
                "name": product.name,
                "marca": product.andel_marca,
                "list_price": product.list_price,
                "precio_cliente": self._price(pricelist, variant) if pricelist else product.list_price,
                "qty_available": variant.qty_available,
                "free_qty": variant.free_qty,
                "andel_estado": product.andel_estado,
                "andel_fecha_consulta": product.andel_fecha_consulta,
                "andel_stock_sev": product.andel_stock_sev,
                "andel_stock_mlg": product.andel_stock_mlg,
                "andel_stock_mad": product.andel_stock_mad,
                "andel_stock_bcn": product.andel_stock_bcn,
                "andel_stock_total": product.andel_stock_total,
            }
            for number, (_pl, price) in enumerate(prices[:MAX_PRICELIST_COLUMNS], start=1):
                vals[f"precio_{number}"] = price
            line_vals.append(vals)
            price_vals += [
                {
                    "sequence": sequence,
                    "es_principal": product == main,
                    "product_tmpl_id": product.id,
                    "default_code": product.default_code,
                    "pricelist_id": pl.id,
                    "precio": price,
                    "es_tarifa_cliente": pl == pricelist,
                }
                for pl, price in prices
            ]
        lines = self.env["icgmotor.price.check.line"].create(
            [{**vals, "check_id": self.id} for vals in line_vals]
        )
        self.env["icgmotor.price.check.price"].create(
            [{**vals, "check_id": self.id} for vals in price_vals]
        )
        self.write(
            {
                "state": "done",
                "pricelist_id": pricelist.id,
                "andel_message": andel_message,
                "main_line_id": lines.filtered("es_principal")[:1].id,
                "cruces": len(crosses),
            }
        )
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
            "name": "Consulta de precios y cruces",
        }

    def action_new(self):
        """Vuelve al asistente para hacer otra consulta."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "view_mode": "form",
            "target": "new",
            "name": "Consulta de precios y cruces",
            "context": {
                "default_partner_id": self.partner_id.id,
            },
        }

    @api.model
    def _price(self, pricelist, variant):
        return pricelist._get_product_price(
            variant, 1.0, currency=pricelist.currency_id, uom=variant.uom_id
        )

    @api.model
    def _andel_refresh(self, products):
        """Consulta en Andel el stock de los productos y devuelve el mensaje
        a mostrar (vacío si todo ha ido bien).

        Si Andel no responde, se muestran los precios igualmente con el
        último stock de Andel que se conociera.
        """
        try:
            action = products.action_andel_check()
        except UserError as exc:
            return f"No se ha podido consultar Andel: {exc.args[0]} Se muestra el último stock conocido."
        params = action.get("params", {})
        if params.get("type") == "warning":
            return params.get("message")
        return False


class IcgmotorPriceCheckLine(models.TransientModel):
    _name = "icgmotor.price.check.line"
    _description = "Artículo o cruce en la consulta de precios"
    _order = "sequence, id"

    check_id = fields.Many2one("icgmotor.price.check", required=True, ondelete="cascade")
    sequence = fields.Integer()
    es_principal = fields.Boolean(string="Artículo consultado")
    product_tmpl_id = fields.Many2one("product.template", string="Producto")
    default_code = fields.Char(string="Referencia")
    name = fields.Char(string="Nombre")
    marca = fields.Char()
    list_price = fields.Float(string="Precio de venta", digits="Product Price")
    precio_cliente = fields.Float(string="Precio cliente", digits="Product Price")
    precio_1 = fields.Float(string="Tarifa 1", digits="Product Price")
    precio_2 = fields.Float(string="Tarifa 2", digits="Product Price")
    precio_3 = fields.Float(string="Tarifa 3", digits="Product Price")
    precio_4 = fields.Float(string="Tarifa 4", digits="Product Price")
    precio_5 = fields.Float(string="Tarifa 5", digits="Product Price")
    precio_6 = fields.Float(string="Tarifa 6", digits="Product Price")
    precio_7 = fields.Float(string="Tarifa 7", digits="Product Price")
    precio_8 = fields.Float(string="Tarifa 8", digits="Product Price")
    qty_available = fields.Float(string="Stock en mano", digits="Product Unit")
    free_qty = fields.Float(string="Stock disponible", digits="Product Unit")
    andel_estado = fields.Selection(
        [
            ("encontrado", "Encontrado"),
            ("no_encontrado", "No encontrado en Andel"),
            ("error", "Error"),
        ],
        string="Andel",
    )
    andel_fecha_consulta = fields.Datetime(string="Consulta Andel")
    andel_stock_sev = fields.Float(string="Andel Sevilla")
    andel_stock_mlg = fields.Float(string="Andel Málaga")
    andel_stock_mad = fields.Float(string="Andel Madrid")
    andel_stock_bcn = fields.Float(string="Andel Barcelona")
    andel_stock_total = fields.Float(string="Andel total")

    def action_open_product(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "product.template",
            "res_id": self.product_tmpl_id.id,
            "view_mode": "form",
            "target": "current",
        }


class IcgmotorPriceCheckPrice(models.TransientModel):
    _name = "icgmotor.price.check.price"
    _description = "Precio de un artículo en una tarifa"
    _order = "sequence, pricelist_id, id"

    check_id = fields.Many2one("icgmotor.price.check", required=True, ondelete="cascade")
    sequence = fields.Integer()
    es_principal = fields.Boolean(string="Artículo consultado")
    product_tmpl_id = fields.Many2one("product.template", string="Producto")
    default_code = fields.Char(string="Referencia")
    pricelist_id = fields.Many2one("product.pricelist", string="Tarifa")
    precio = fields.Float(digits="Product Price")
    es_tarifa_cliente = fields.Boolean(string="Tarifa del cliente")
