# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
"""Campos y ventana del comentario para el operario.

La ventana es el aviso estándar de los onchange de Odoo (``warning`` de tipo
``dialog``): un diálogo con el título, el texto y el botón Cerrar. Odoo junta
en un solo diálogo los avisos que salen en el mismo cambio.
"""
from odoo import fields, models


class IcgmotorOperatorCommentMixin(models.AbstractModel):
    _name = "icgmotor.operator.comment.mixin"
    _description = "Comentario para el operario"

    icgmotor_comment = fields.Text(
        string="Comentario para el operario",
        help="Texto que se muestra en una ventana al seleccionar este registro "
        "en un TPV, pedido, factura, albarán o en la consulta de precios.",
    )
    icgmotor_show_comment = fields.Boolean(
        string="Mostrar comentario",
        help="Si está marcado, el comentario se muestra en una ventana cada vez "
        "que se selecciona este registro.",
    )

    def _icgmotor_comment_title(self):
        self.ensure_one()
        return self.display_name

    def _icgmotor_comment_records(self):
        """Registros cuyo comentario se muestra al seleccionar ``self``."""
        return self

    def _icgmotor_comment_warning(self):
        """Aviso de onchange con los comentarios a mostrar, o ``None``."""
        parts = []
        for record in self._icgmotor_comment_records():
            text = (record.icgmotor_comment or "").strip()
            if record.icgmotor_show_comment and text:
                parts.append((record._icgmotor_comment_title(), text))
        if not parts:
            return None
        if len(parts) == 1:
            title, message = parts[0]
        else:
            title = parts[0][0]
            message = "\n\n".join(f"{t}:\n{m}" for t, m in parts)
        return {"warning": {"title": f"Aviso: {title}", "message": message, "type": "dialog"}}
