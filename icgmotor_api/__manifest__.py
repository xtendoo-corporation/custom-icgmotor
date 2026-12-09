# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
{
    "name": "ICG Motor - API",
    "summary": (
        "Base de la API JSON para programas externos: tokens de acceso, "
        "autenticación, registro de peticiones y test de conexión."
    ),
    "version": "19.0.1.0.0",
    "category": "Technical",
    "author": "Xtendoo",
    "website": "https://www.xtendoo.es",
    "license": "LGPL-3",
    "depends": ["base"],
    "data": [
        "security/ir.model.access.csv",
        "data/ir_cron.xml",
        "views/icgmotor_api_token_views.xml",
        "views/icgmotor_api_log_views.xml",
        "views/menuitems.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
