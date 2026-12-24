import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("icgmotor_operator_comment_price_check", {
    steps: () => [
        {
            trigger: ".o_dialog div[name='partner_id'] input",
            run: "edit Talleres Comentario",
        },
        {
            trigger: ".o-autocomplete--dropdown-item a:contains('Talleres Comentario')",
            run: "click",
        },
        {
            content: "Ventana con el comentario del cliente",
            trigger: ".o_dialog .modal-body:contains('Paga solo al contado.')",
        },
        {
            trigger: ".o_dialog:has(.modal-body:contains('Paga solo al contado.')) .modal-footer button",
            run: "click",
        },
        {
            trigger: ".o_dialog div[name='product_tmpl_id'] input",
            run: "edit TCOMUI",
        },
        {
            trigger: ".o-autocomplete--dropdown-item a:contains('TCOMUI')",
            run: "click",
        },
        {
            content: "Ventana con el comentario del artículo",
            trigger: ".o_dialog .modal-body:contains('Comprobar referencia del motor.')",
        },
    ],
});
