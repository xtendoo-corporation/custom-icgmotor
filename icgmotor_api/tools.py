# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
"""Utilidades para validar los datos recibidos por la API y calcular cambios.

Los errores de validación se lanzan como ``UserError`` con un mensaje
pensado para el programa externo; los endpoints por lotes los convierten en un
resultado ``error`` para ese elemento sin abortar el resto del lote.
"""

from odoo import Command
from odoo.exceptions import UserError
from odoo.tools import float_compare


def get_str(item, key, required=False, allow_empty=False):
    """Texto recortado. ``None`` / ``""`` devuelven ``False`` si se permite."""
    value = item.get(key)
    if value is None or (isinstance(value, str) and not value.strip()):
        if required or not allow_empty:
            raise UserError(f"El campo '{key}' es obligatorio y no puede estar vacío.")
        return False
    if isinstance(value, bool) or not isinstance(value, str | int | float):
        raise UserError(f"El campo '{key}' debe ser un texto.")
    return str(value).strip()


def get_float(item, key):
    value = item.get(key)
    if isinstance(value, bool) or value is None:
        raise UserError(f"El campo '{key}' debe ser numérico.")
    try:
        return float(str(value).replace(",", ".")) if isinstance(value, str) else float(value)
    except ValueError as e:
        raise UserError(f"El campo '{key}' debe ser numérico.") from e


def get_bool(item, key):
    value = item.get(key)
    if not isinstance(value, bool):
        raise UserError(f"El campo '{key}' debe ser true o false.")
    return value


def compute_changes(record, vals):
    """Devuelve el subconjunto de ``vals`` que difiere de ``record``.

    Admite valores simples, ids para many2one y listas de ids para many2many
    (que se convierten en ``Command.set``). Si ``record`` está vacío devuelve
    ``vals`` tal cual (preparado para ``create``).
    """
    changes = {}
    for fname, value in vals.items():
        field = record._fields[fname]
        if field.type == "many2many":
            if not record or set(record[fname].ids) != set(value):
                changes[fname] = [Command.set(value)]
            continue
        if not record:
            changes[fname] = value
            continue
        current = record[fname]
        if field.type == "many2one":
            differs = current.id != (value or False)
        elif field.type in ("float", "monetary"):
            differs = float_compare(current or 0.0, value or 0.0, precision_digits=6) != 0
        else:
            differs = (current or False) != (value or False)
        if differs:
            changes[fname] = value
    return changes
