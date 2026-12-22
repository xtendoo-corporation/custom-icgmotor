# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
"""Sesión «000» de cada TPV para los tickets de GESTOOL.

Los tickets de la API no van a la sesión del cajero sino a una sesión propia
del TPV, ``<TPV>/000``, que crea la API al llegar el primer ticket y que
nadie abre ni usa desde la pantalla del TPV. Se crea como sesión de
recuperación (``rescue``): Odoo la ignora al comprobar que solo haya una
sesión abierta por TPV y no la toma como sesión actual del cajero. Al
cerrarla, el efectivo esperado se da por contado (sin descuadre).

Es una sola sesión: sigue abierta hasta que se cierra a mano. Si se cierra,
el siguiente ticket crea otra ``<TPV>/000``.
"""

from odoo import api, fields, models
from odoo.exceptions import UserError

GESTOOL_SESSION_SUFFIX = "000"


class PosSession(models.Model):
    _inherit = "pos.session"

    icgmotor_gestool = fields.Boolean(
        string="Sesión GESTOOL (000)",
        readonly=True,
        copy=False,
        index=True,
        help="Sesión de los tickets recibidos de GESTOOL por la API.",
    )

    @api.model
    def _icgmotor_gestool_session_domain(self, config):
        return [
            ("config_id", "=", config.id),
            ("icgmotor_gestool", "=", True),
            ("state", "!=", "closed"),
        ]

    @api.model
    def _icgmotor_find_gestool_session(self, config):
        return self.search(self._icgmotor_gestool_session_domain(config), order="id", limit=1)

    @api.model
    def _icgmotor_get_gestool_session(self, config):
        """Sesión 000 abierta de ``config``; la crea si no hay ninguna."""
        session = self._icgmotor_find_gestool_session(config)
        if not session:
            # Bloquea el TPV para que dos peticiones simultáneas no creen dos
            # sesiones 000.
            self.env.cr.execute(
                "SELECT id FROM pos_config WHERE id = %s FOR UPDATE", [config.id]
            )
            session = self._icgmotor_find_gestool_session(config)
        if not session:
            session = self.with_context(skip_auto_open=True).create(
                {
                    "config_id": config.id,
                    "user_id": self.env.uid,
                    "name": f"{config.name}/{GESTOOL_SESSION_SUFFIX}",
                    "rescue": True,
                    "icgmotor_gestool": True,
                    "state": "opened",
                    "start_at": fields.Datetime.now(),
                    "cash_register_balance_start": 0.0,
                }
            )
        elif session.state != "opened":
            raise UserError(
                f"La sesión {session.name} se está cerrando: reintenta cuando "
                "termine el cierre."
            )
        return session
