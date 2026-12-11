/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { ClosingPopup } from "@pos_conventional_session_management/js/closing_popup";

patch(ClosingPopup.prototype, {
    /** Métodos de pago que sí se cuentan/concilian en el cierre. */
    get regularPaymentMethods() {
        return this.state.paymentMethods.filter((pm) => !pm.icgmotor_non_cash);
    },

    /** Métodos «No efectivo»: solo informativos, sin recuento. */
    get nonCashPaymentMethods() {
        return this.state.paymentMethods.filter((pm) => pm.icgmotor_non_cash);
    },
});
