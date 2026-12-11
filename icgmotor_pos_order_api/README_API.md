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
- **TPV:** el indicado en el **usuario** del token (ficha del usuario >
  Preferencias > *Punto de venta API (GESTOOL)*; también editable desde el
  token). Si no tiene y solo hay un TPV, se usa ese.
- **Permisos del usuario del token:** Punto de venta / Administrador y
  Facturación.

## Requisito: caja abierta

Los pedidos solo se registran si la sesión del TPV está **abierta** (el cajero
ha abierto la caja en Odoo y validado el recuento inicial). Si no, la petición
entera se rechaza con HTTP **409** `SESSION_NOT_OPEN` y no se registra nada:
GESTOOL debe reintentar más tarde.

`GET /pos/session`

```json
{"success": true, "code": "SESSION_OPEN", "tpv": "ICG MOTOR", "sesion_abierta": true,
 "sesion": "ICG MOTOR/00003", "abierta_desde": "2026-12-11 07:58:12", "responsable": "Administrador"}
```

## Registrar tickets

`POST /pos/orders` — hasta **50** tickets por petición.

```json
{
  "pedidos": [
    {
      "referencia_externa": "T1-000123",
      "fecha": "2026-12-11 10:35:00",
      "cliente": "0000001",
      "observaciones": "Recoge en tienda",
      "lineas": [
        {"referencia": "282119", "cantidad": 2, "precio": 50.00, "descuento": 10},
        {"codigo_barras": "8400000000017", "cantidad": 1, "precio": 4.25},
        {"referencia": "MO", "cantidad": 0.5, "precio": 36.30,
         "descripcion": "Mano de obra montaje", "porcentaje_iva": 21}
      ],
      "pagos": [
        {"forma_pago": "tarjeta", "importe": 80.00},
        {"forma_pago": "efectivo", "importe": 40.00}
      ],
      "total": 112.40
    }
  ]
}
```

### Cabecera del ticket

| Campo | Tipo | Obligatorio | Notas |
|---|---|---|---|
| `referencia_externa` | texto | **Sí** | Número de ticket de GESTOOL, **único**. Si ya se registró, no se crea de nuevo (resultado `duplicado`): se puede reenviar sin miedo a duplicar. |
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
En el ejemplo: 50 × 2 × 0,90 = 90,00 + 4,25 + 36,30 × 0,5 = 18,15 → **112,40**;
se pagan 80 con tarjeta y 40 en efectivo, y Odoo registra 7,60 de cambio.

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
{"referencia_externa": "T1-000124",
 "lineas": [{"referencia": "282119", "cantidad": -1, "precio": 49.72}],
 "pagos": [{"forma_pago": "efectivo", "importe": -49.72}]}
```

### Respuesta

Cada ticket se procesa de forma independiente: uno con error no impide
registrar los demás.

```json
{
  "success": true, "code": "BATCH_OK", "sesion": "ICG MOTOR/00003",
  "total": 2, "creados": 1, "duplicados": 1, "errores": 0, "con_avisos": 0,
  "resultados": [
    {"indice": 0, "referencia_externa": "T1-000123", "resultado": "creado",
     "id": 57, "pedido": "ICG MOTOR/0042", "factura": "INV/2026/00042", "total": 112.40},
    {"indice": 1, "referencia_externa": "T1-000122", "resultado": "duplicado",
     "id": 56, "pedido": "ICG MOTOR/0041"}
  ]
}
```

`resultado`: `creado`, `duplicado` o `error` (con `mensaje`). Puede traer
`avisos` (cliente no encontrado, ajuste de redondeo, total distinto…).

GESTOOL debe marcar el ticket como enviado cuando el resultado sea `creado` o
`duplicado`, y reintentar los `error` tras corregir la causa.

## Consultas y conciliación

`GET /pos/orders?fecha=2026-12-11` → tickets recibidos ese día (hora local),
con `importe_total`. También `?referencia_externa=T1-000123`. Paginado con
`limit` / `offset`.

`POST /pos/orders/status` con `{"referencias": ["T1-000123", "T1-000999"]}`
(máx. 500) → `encontrados` (con su pedido y factura) y `no_encontrados`.
Útil para comprobar al final del día que no falta ningún ticket.
