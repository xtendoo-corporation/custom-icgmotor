# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
{
    "name": "ICG Motor - API de Tarifas (Precio 1 a Precio 6)",
    "summary": (
        "Carga y actualiza desde GESTOOL los 6 precios de cada artículo en las "
        "tarifas Precio 1 a Precio 6, en una sola pasada por los artículos."
    ),
    "version": "19.0.1.1.0",
    "category": "Sales/Sales",
    "author": "Xtendoo",
    "website": "https://www.xtendoo.es",
    "license": "LGPL-3",
    "depends": ["icgmotor_product_api"],
    "data": [
        "views/product_pricelist_views.xml",
    ],
    "post_init_hook": "post_init_hook",
    "installable": True,
    "application": False,
    "auto_install": False,
}
