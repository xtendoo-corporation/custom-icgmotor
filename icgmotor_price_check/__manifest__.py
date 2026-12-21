# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
{
    "name": "ICG Motor - Consulta de precios y cruces",
    "summary": (
        "Asistente que muestra, para un cliente y un artículo, el precio en "
        "cada tarifa, sus cruces con sus precios y el stock propio y de Andel."
    ),
    "version": "19.0.1.0.0",
    "category": "Inventory/Inventory",
    "author": "Xtendoo",
    "website": "https://www.xtendoo.es",
    "license": "LGPL-3",
    "depends": ["stock", "sale", "point_of_sale", "icgmotor_andel"],
    "data": [
        "security/ir.model.access.csv",
        "wizards/price_check_views.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
