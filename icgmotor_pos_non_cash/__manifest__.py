# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
{
    "name": "ICG Motor - Método de pago «No efectivo»",
    "summary": (
        "Método de pago genérico para transferencias, cheques, Bizum y otras "
        "operaciones que no son ni efectivo ni tarjeta, con diario propio y "
        "apartado separado (sin recuento) en el cierre de caja."
    ),
    "version": "19.0.1.0.0",
    "category": "Sales/Point of Sale",
    "author": "Xtendoo",
    "website": "https://www.xtendoo.es",
    "license": "LGPL-3",
    "depends": [
        "point_of_sale",
        "icgmotor_pos_order_api",
        "pos_conventional_session_management",
    ],
    "data": [
        "data/non_cash_method.xml",
        "views/pos_payment_method_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "icgmotor_pos_non_cash/static/src/js/closing_popup.js",
            "icgmotor_pos_non_cash/static/src/xml/closing_popup.xml",
        ],
    },
    "installable": True,
    "application": False,
    "auto_install": False,
}
