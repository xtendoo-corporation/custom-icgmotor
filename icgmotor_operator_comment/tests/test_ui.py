# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
import contextlib
import importlib.util
from types import SimpleNamespace
from unittest.mock import patch

from odoo.tests import HttpCase, new_test_user, tagged

# xtendoo_login_user_detail registra la IP de cada inicio de sesión leyendo
# la petición HTTP, que no existe en el login de los tests de navegador.
_LOGIN_DETAIL = "odoo.addons.xtendoo_login_user_detail.models.res_users"


def _login_detail_patch():
    if importlib.util.find_spec("odoo.addons.xtendoo_login_user_detail") is None:
        return contextlib.nullcontext()
    fake = SimpleNamespace(httprequest=SimpleNamespace(environ={"REMOTE_ADDR": "127.0.0.1"}))
    return patch(f"{_LOGIN_DETAIL}.request", fake)


@tagged("post_install", "-at_install")
class TestOperatorCommentUi(HttpCase):
    def test_price_check_tour(self):
        """Al elegir cliente y artículo en la consulta de precios sale la ventana."""
        self.env["res.partner"].create({
            "name": "Talleres Comentario",
            "icgmotor_comment": "Paga solo al contado.",
            "icgmotor_show_comment": True,
        })
        self.env["product.template"].create({
            "name": "Filtro comentario", "default_code": "TCOMUI",
            "icgmotor_comment": "Comprobar referencia del motor.",
            "icgmotor_show_comment": True,
        })
        new_test_user(
            self.env, login="icgmotor_operator_tour",
            groups="base.group_user,stock.group_stock_user,sales_team.group_sale_salesman",
        )
        action = self.env.ref("icgmotor_price_check.action_icgmotor_price_check")
        with _login_detail_patch():
            self.start_tour(
                f"/odoo/action-{action.id}",
                "icgmotor_operator_comment_price_check",
                login="icgmotor_operator_tour",
            )
