# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
{
    "name": "ICG Motor - Documentos en A4",
    "summary": (
        "Tickets del TPV (pos conventional), albaranes y facturas se emiten "
        "exclusivamente en formato A4."
    ),
    "version": "19.0.1.0.0",
    "category": "Sales/Point of Sale",
    "author": "Xtendoo",
    "website": "https://www.xtendoo.es",
    "license": "LGPL-3",
    "depends": [
        "account",
        "stock",
        "sale",
        "purchase",
        "point_of_sale",
        "pos_conventional_receipt_custom",
    ],
    "data": [
        "report/pos_receipt_a4.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
