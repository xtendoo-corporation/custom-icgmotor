# API ICG Motor – Pedidos de TPV

Registra en el punto de venta de Odoo las **ventas ya cobradas** en GESTOOL.
Cada ticket se convierte en un pedido de TPV pagado, con su salida de stock y
**siempre con factura**, emitida en el diario **GESTOOL** (código `GEST`, con
serie propia para las rectificativas), para distinguirlas de las del TPV:

- sin `cliente` → factura simplificada (contacto *Simplified invoice partner*);
- con `cliente` → factura a nombre del cliente.

Conexión, token, formato de respuestas y registro de peticiones: igual que en
la API de artículos (ver `icgmotor_product_api/README_API.md`).

- **URL base:** `https://icgmotor.xtd.es/api/icgmotor/v1`
- **Permisos del usuario del token:** Punto de venta / Administrador y
  Facturación.

## Punto de venta y sesión 000

Cada ticket indica en `punto_venta` el **nombre del punto de venta** de Odoo
(Punto de venta > Configuración > Puntos de venta), p. ej. `"ICG MOTOR"`. No
distingue mayúsculas. Si no se envía, se usa el TPV indicado en el **usuario**
del token (ficha del usuario > Preferencias > *Punto de venta API (GESTOOL)*);
si no tiene y solo hay un TPV, ese.

Los tickets **no** van a la caja del cajero, sino a la sesión **000** de ese
punto de venta (`ICG MOTOR/000`), para separarlos de las ventas hechas en el
TPV de Odoo:

- La crea la API con el primer ticket. Nadie tiene que abrir caja: se puede
  enviar a cualquier hora, esté o no abierta la caja del cajero.
- Es **una sola sesión**: sigue abierta y acumula todos los tickets hasta que
  se cierre a mano (Punto de venta > Sesiones, filtro *Sesiones GESTOOL
  (000)* > *Cerrar sesión y contabilizar*). Al cerrarla se contabiliza y el
  efectivo se da por cuadrado. El siguiente ticket crea otra `…/000`.
- Mientras esté abierta, Odoo no deja cambiar algunos ajustes del TPV (métodos
  de pago, redondeo de efectivo…): para cambiarlos hay que cerrar antes la 000.

`GET /pos/session?punto_venta=ICG MOTOR` → estado de su sesión 000.

```json
{"success": true, "code": "SESSION_OPEN", "punto_venta": "ICG MOTOR", "sesion_abierta": true,
 "sesion": "ICG MOTOR/000", "abierta_desde": "2026-12-22 08:00:12", "tickets": 125,
 "importe_total": 8450.37}
```

Si aún no existe: `"code": "SESSION_NOT_CREATED"`, `"sesion_abierta": false`.
Punto de venta inexistente: HTTP 404 `POS_NOT_FOUND`.

## Registrar tickets

`POST /pos/orders` — hasta **50** tickets por petición.

```json
{
  "pedidos": [
    {
      "referencia_externa": "000123",
      "punto_venta": "ICG MOTOR",
      "fecha": "2026-12-22 09:15:00",
      "lineas": [
        {"referencia": "0003362", "cantidad": 1, "precio": 24.18},
        {"referencia": "0064919", "cantidad": 2, "precio": 32.72, "descuento": 5}
      ],
      "pagos": [
        {"forma_pago": "efectivo", "importe": 100.00}
      ],
      "total": 86.35
    },
    {
      "referencia_externa": "000124",
      "punto_venta": "ICG MOTOR",
      "fecha": "2026-12-22 10:02:31",
      "cliente": "0000123",
      "observaciones": "Montaje en taller",
      "lineas": [
        {"referencia": "0834499", "cantidad": 1, "precio": 36.42,
         "descripcion": "Pastillas Brembo delanteras"},
        {"codigo_barras": "8020584000000", "cantidad": 1, "precio": 12.10,
         "porcentaje_iva": 21}
      ],
      "pagos": [
        {"forma_pago": "tarjeta", "importe": 48.52}
      ],
      "total": 48.52
    },
    {
      "referencia_externa": "000125",
      "punto_venta": "ICG MOTOR",
      "fecha": "2026-12-22 11:40:00",
      "cliente": "0000123",
      "lineas": [
        {"referencia": "0485105", "cantidad": 2, "precio": 55.38}
      ],
      "pagos": [
        {"forma_pago": "no_efectivo", "importe": 60.76},
        {"forma_pago": "tarjeta", "importe": 50.00}
      ],
      "total": 110.76
    }
  ]
}
```

- `000123`: factura simplificada; paga 100 en efectivo y Odoo registra
  13,65 de cambio.
- `000124`: factura al cliente; la segunda línea lleva un IVA distinto del
  del artículo.
- `000125`: pago repartido entre dos formas de pago.

### Cabecera del ticket

| Campo | Tipo | Obligatorio | Notas |
|---|---|---|---|
| `referencia_externa` | texto | **Sí** | Número de ticket de GESTOOL, **único** (no se repite entre puntos de venta). Si ya se registró, no se crea de nuevo (resultado `duplicado`): se puede reenviar sin miedo a duplicar. |
| `punto_venta` | texto | Recomendado | Nombre del punto de venta de Odoo; el ticket va a su sesión 000. Si no se envía, el TPV del usuario del token. Si no existe → error en ese ticket (el mensaje lista los nombres válidos). |
| `fecha` | texto | No | `AAAA-MM-DD HH:MM:SS` en **hora local** (Madrid). Si no se envía: ahora. |
| `cliente` | texto | No | Referencia del contacto en Odoo; se busca tal cual y con prefijo `C` (`0000001` → `C0000001`). Sin cliente o si no existe → factura simplificada (en el segundo caso, con aviso). |
| `observaciones` | texto | No | Nota del ticket. |
| `lineas` | lista | **Sí** | Ver abajo. |
| `pagos` | lista | **Sí** | Ver abajo. |
| `total` | número | No | Total del ticket en GESTOOL. Si no coincide con el que calcula Odoo, se registra igual y se devuelve un aviso. |

### Líneas

| Campo | Tipo | Obligatorio | Notas |
|---|---|---|---|
| `referencia` | texto | Uno de los dos | Referencia del artículo (la misma que se envía en `/products`). |
| `codigo_barras` | texto | Uno de los dos | Si no se envía `referencia`. |
| `cantidad` | número | **Sí** | Distinta de 0. **Negativa = devolución.** |
| `precio` | número | **Sí** | Precio unitario **con IVA incluido**, antes del descuento. |
| `descuento` | número | No | % de descuento de la línea (0–100). |
| `descripcion` | texto | No | Texto de la línea; por defecto, el nombre del artículo. |
| `porcentaje_iva` | número | No | IVA de la línea si difiere del del artículo en Odoo. |

Importe de la línea = `precio × cantidad × (1 − descuento/100)`, IVA incluido.
En el primer ticket: 24,18 + 32,72 × 2 × 0,95 = 62,17 → **86,35**.

### Pagos

| Campo | Tipo | Notas |
|---|---|---|
| `forma_pago` | texto | `efectivo`, `tarjeta`, `no_efectivo` (transferencia, cheque, Bizum… si está instalado `icgmotor_pos_non_cash`), `cuenta_cliente` (requiere `cliente`) o el nombre exacto de un método de pago del TPV. |
| `importe` | número | Negativo en devoluciones. |

- La suma de los pagos debe coincidir con el total del ticket.
- Si se paga **de más en efectivo** (se envía lo entregado), Odoo registra el
  **cambio** automáticamente.
- Diferencias de hasta **0,02 €** por redondeo se ajustan en el último pago y
  se devuelve un aviso. Más diferencia → error en ese ticket.

### Devoluciones

Ticket con cantidades negativas y pagos negativos. Genera una factura
rectificativa.

```json
{"referencia_externa": "000126", "punto_venta": "ICG MOTOR",
 "observaciones": "Devolución del ticket 000123",
 "lineas": [{"referencia": "0003362", "cantidad": -1, "precio": 24.18}],
 "pagos": [{"forma_pago": "efectivo", "importe": -24.18}]}
```

### Respuesta

Cada ticket se procesa de forma independiente: uno con error no impide
registrar los demás.

```json
{
  "success": false, "code": "BATCH_WITH_ERRORS", "message": "1 de 3 pedidos con error.",
  "total": 3, "creados": 1, "duplicados": 1, "errores": 1, "con_avisos": 0,
  "resultados": [
    {"indice": 0, "referencia_externa": "000123", "punto_venta": "ICG MOTOR",
     "sesion": "ICG MOTOR/000", "resultado": "creado", "id": 57,
     "pedido": "ICG MOTOR/0042", "factura": "GEST/2026/00042", "total": 86.35},
    {"indice": 1, "referencia_externa": "000122", "punto_venta": "ICG MOTOR",
     "sesion": "ICG MOTOR/000", "resultado": "duplicado", "id": 56,
     "pedido": "ICG MOTOR/0041"},
    {"indice": 2, "referencia_externa": "000127", "resultado": "error",
     "mensaje": "No existe ningún punto de venta llamado 'CAJA 9' (puntos de venta: 'ICG MOTOR')."}
  ]
}
```

`resultado`: `creado`, `duplicado` o `error` (con `mensaje`). Puede traer
`avisos` (cliente no encontrado, ajuste de redondeo, total distinto…).

GESTOOL debe marcar el ticket como enviado cuando el resultado sea `creado` o
`duplicado`, y reintentar los `error` tras corregir la causa.

## Consultas y conciliación

`GET /pos/orders?fecha=2026-12-22` → tickets recibidos ese día (hora local),
con `importe_total`. Se puede añadir `&punto_venta=ICG MOTOR`. También
`?referencia_externa=000123`. Paginado con `limit` / `offset`.

`POST /pos/orders/status` con `{"referencias": ["000123", "000999"]}`
(máx. 500) → `encontrados` (con su pedido y factura) y `no_encontrados`.
Útil para comprobar al final del día que no falta ningún ticket.
