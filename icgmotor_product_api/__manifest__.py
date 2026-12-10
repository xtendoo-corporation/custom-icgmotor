# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
{
    "name": "ICG Motor - API de Artículos y Familias",
    "summary": (
        "Endpoints JSON para que un programa externo consulte, cree y "
        "modifique artículos, familias y tipos de artículo."
    ),
    "version": "19.0.1.1.0",
    "category": "Sales/Point of Sale",
    "author": "Xtendoo",
    "website": "https://www.xtendoo.es",
    "license": "LGPL-3",
    "depends": ["icgmotor_api", "point_of_sale", "purchase", "product_dimension"],
    "data": [
        "data/decimal_precision.xml",
        "views/product_category_views.xml",
        "views/product_tag_views.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
