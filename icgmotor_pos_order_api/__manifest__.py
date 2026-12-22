# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
{
    "name": "ICG Motor - API de Pedidos de TPV",
    "summary": (
        "Endpoint JSON para registrar en el punto de venta de Odoo las ventas "
        "ya cobradas en un programa externo (GESTOOL), con pagos, albarán y "
        "factura simplificada."
    ),
    "version": "19.0.1.1.1",
    "category": "Sales/Point of Sale",
    "author": "Xtendoo",
    "website": "https://www.xtendoo.es",
    "license": "LGPL-3",
    "depends": [
        "icgmotor_api",
        "icgmotor_product_api",
        "point_of_sale",
        "l10n_es",
        # Tras l10n_es_pos: el diario GESTOOL prevalece sobre el de simplificadas
        "l10n_es_pos",
    ],
    "data": [
        "data/gestool_journal.xml",
        "views/icgmotor_api_token_views.xml",
        "views/res_users_views.xml",
        "views/pos_config_views.xml",
        "views/pos_order_views.xml",
        "views/pos_session_views.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
