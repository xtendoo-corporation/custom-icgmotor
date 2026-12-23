# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
from . import controllers
from . import models


def post_init_hook(env):
    # Las 6 tarifas existen desde la instalación (para asignarlas a clientes
    # antes de la primera carga de precios).
    env["product.pricelist"]._icgmotor_price_pricelists()
