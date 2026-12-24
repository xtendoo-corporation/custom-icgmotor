# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
{
    "name": "ICG Motor - Comentarios para el operario",
    "summary": (
        "Comentario en clientes y artículos que se muestra en una ventana al "
        "seleccionarlos en TPV, ventas, compras, facturas, albaranes y en la "
        "consulta de precios."
    ),
    "version": "19.0.1.0.0",
    "category": "Sales/Sales",
    "author": "Xtendoo",
    "website": "https://www.xtendoo.es",
    "license": "LGPL-3",
    "depends": [
        "account",
        "sale",
        "purchase",
        "stock",
        "point_of_sale",
        "icgmotor_price_check",
    ],
    "data": [
        "views/res_partner_views.xml",
        "views/product_template_views.xml",
    ],
    "assets": {
        "web.assets_tests": [
            "icgmotor_operator_comment/static/tests/tours/*.js",
        ],
    },
    "installable": True,
    "application": False,
    "auto_install": False,
}
