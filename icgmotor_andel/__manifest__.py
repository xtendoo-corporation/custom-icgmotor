# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
{
    "name": "ICG Motor - Conector Andel Automoción",
    "summary": (
        "Conexión con la API pública de Andel Automoción: consulta de stock "
        "y precios de artículos desde productos y pedidos de compra."
    ),
    "version": "19.0.1.0.1",
    "category": "Inventory/Purchase",
    "author": "Xtendoo",
    "website": "https://www.xtendoo.es",
    "license": "LGPL-3",
    "depends": ["base_setup", "purchase"],
    "external_dependencies": {"python": ["requests"]},
    "data": [
        "security/ir.model.access.csv",
        "data/ir_cron.xml",
        "views/andel_api_log_views.xml",
        "views/res_config_settings_views.xml",
        "views/product_template_views.xml",
        "views/purchase_order_views.xml",
        "wizards/andel_article_search_views.xml",
        "views/menuitems.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
