# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
{
    "name": "ICG Motor - Importador de cruces",
    "summary": (
        "Importa desde Excel las equivalencias entre marcas (cruces) y las "
        "guarda como productos opcionales de venta y del TPV."
    ),
    "version": "19.0.1.0.0",
    "category": "Inventory/Inventory",
    "author": "Xtendoo",
    "website": "https://www.xtendoo.es",
    "license": "LGPL-3",
    "depends": ["stock", "sale", "point_of_sale"],
    "external_dependencies": {"python": ["xlrd", "openpyxl"]},
    "data": [
        "security/ir.model.access.csv",
        "wizards/product_cross_import_views.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
