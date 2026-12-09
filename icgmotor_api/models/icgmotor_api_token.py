# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
"""Tokens de acceso para programas externos que consumen la API de ICG Motor.

Cada token va asociado a un usuario interno de Odoo: las peticiones
autenticadas con el token se ejecutan **como ese usuario** (sin sudo), de modo
que se respetan sus permisos y queda trazabilidad en ``create_uid`` /
``write_uid`` de los registros creados o modificados.

Igual que en Matriz Almonte, el token se guarda en texto plano para que el
administrador pueda consultarlo y volver a entregarlo. Solo los
administradores (``base.group_system``) tienen acceso al modelo.
"""

import logging
import secrets

from psycopg2 import errors as pg_errors

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)

TOKEN_MIN_LENGTH = 32


class IcgmotorApiToken(models.Model):
    _name = "icgmotor.api.token"
    _description = "Token de Acceso API - ICG Motor"
    _order = "name"

    name = fields.Char(
        string="Nombre / Descripción",
        required=True,
        help="Nombre descriptivo de la integración (p.ej. 'Programa de gestión').",
    )
    token = fields.Char(
        copy=False,
        readonly=True,
        help=(
            "Debe enviarse en la cabecera 'Authorization: Bearer <token>'. "
            "Se genera automáticamente al crear el registro."
        ),
    )
    user_id = fields.Many2one(
        comodel_name="res.users",
        string="Usuario",
        required=True,
        domain=[("share", "=", False)],
        help=(
            "Usuario interno con el que se ejecutan las peticiones de este token. "
            "Necesita permisos sobre los datos que la integración va a modificar "
            "(p.ej. Inventario / Administrador para artículos y familias)."
        ),
    )
    active = fields.Boolean(
        default=True,
        help="Un token archivado es rechazado por la API.",
    )
    last_used_at = fields.Datetime(string="Último uso", readonly=True, copy=False)
    notes = fields.Text(string="Notas")
    log_ids = fields.One2many(
        comodel_name="icgmotor.api.log",
        inverse_name="token_id",
        string="Peticiones",
    )
    log_count = fields.Integer(string="Nº peticiones", compute="_compute_log_count")

    _token_unique = models.Constraint(
        "UNIQUE(token)",
        "Ya existe un token con ese valor.",
    )

    def _compute_log_count(self):
        data = self.env["icgmotor.api.log"]._read_group(
            [("token_id", "in", self.ids)], ["token_id"], ["__count"]
        )
        counts = {token.id: count for token, count in data}
        for rec in self:
            rec.log_count = counts.get(rec.id, 0)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("token"):
                vals["token"] = self._generate_token()
        return super().create(vals_list)

    @api.constrains("token")
    def _check_token_length(self):
        for rec in self:
            if len(rec.token or "") < TOKEN_MIN_LENGTH:
                raise ValidationError(
                    _(
                        "El token debe tener al menos %(min)d caracteres.",
                        min=TOKEN_MIN_LENGTH,
                    )
                )

    def action_regenerate_token(self):
        self.ensure_one()
        self.token = self._generate_token()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Token regenerado"),
                "message": _(
                    "Se ha generado un nuevo token para '%(name)s'. El anterior "
                    "ha dejado de funcionar: actualiza el programa externo.",
                    name=self.name,
                ),
                "type": "success",
                "sticky": False,
                "next": {"type": "ir.actions.client", "tag": "soft_reload"},
            },
        }

    def action_view_logs(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Peticiones de %(name)s", name=self.name),
            "res_model": "icgmotor.api.log",
            "view_mode": "list,form",
            "domain": [("token_id", "=", self.id)],
        }

    @api.model
    def _authenticate(self, raw_token):
        """Devuelve el token activo que coincide con ``raw_token`` (o vacío).

        Rechaza también tokens cuyo usuario esté archivado.
        """
        if not raw_token or len(raw_token) < TOKEN_MIN_LENGTH:
            return self.browse()
        token = self.sudo().search(
            [("token", "=", raw_token), ("active", "=", True)], limit=1
        )
        if not token or not token.user_id.active:
            return self.browse()
        try:
            with self.env.cr.savepoint():
                token.last_used_at = fields.Datetime.now()
        except pg_errors.SerializationFailure:
            # Peticiones concurrentes con el mismo token: no es crítico.
            pass
        return token

    @staticmethod
    def _generate_token():
        """Token URL-safe de 256 bits (43 caracteres)."""
        return secrets.token_urlsafe(32)
