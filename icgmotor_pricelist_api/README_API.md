# API ICG Motor – Tarifas (Precio 1 a Precio 6)

Carga y actualiza desde GESTOOL los **6 precios de la ficha de artículo**
(`pVenta1` … `pVenta6`) en seis tarifas de Odoo, recorriendo los artículos **una
sola vez**: cada elemento del JSON lleva los 6 precios de un artículo.

| Precio GESTOOL | Clave JSON | Tarifa en Odoo | Dónde se guarda |
|----------------|------------|----------------|-----------------|
| `pVenta1` | `precio_1` | Precio 1 | Precio de venta del artículo (el mismo campo que `precio_venta` de la API de artículos) |
| `pVenta2` | `precio_2` | Precio 2 | Línea de precio fijo del artículo en la tarifa |
| `pVenta3` | `precio_3` | Precio 3 | ídem |
| `pVenta4` | `precio_4` | Precio 4 | ídem |
| `pVenta5` | `precio_5` | Precio 5 | ídem |
| `pVenta6` | `precio_6` | Precio 6 | ídem |

- Todos los precios son **sin IVA**, como `precio_venta`.
- Las 6 tarifas se crean al instalar el módulo (si ya había una tarifa con ese
  nombre, se reutiliza). Se pueden renombrar en Odoo: la API las identifica por su
  número de precio, no por el nombre.
- Un artículo **sin precio** en una tarifa (no se ha enviado nunca, o se envió
  `null` / `0`) usa en esa tarifa su precio de venta (precio 1).
- Conexión, token, cabeceras, formato de respuesta y registro de peticiones:
  igual que la API de artículos (ver `icgmotor_product_api/README_API.md`).

## Flujo recomendado con GESTOOL

1. **Artículos primero.** Un precio solo se puede cargar si el artículo ya existe en
   Odoo (`POST /products`).
2. **Carga inicial de precios:** recorrer los artículos de GESTOOL una vez y enviar
   `POST /prices` en lotes de hasta **1000 artículos** con sus 6 precios.
3. **Actualización:** enviar los artículos cuyos precios hayan cambiado
   (o todos: lo que no cambia se contesta `sin_cambios` y no se toca).
4. **Artículos nuevos:** en `POST /products` se pueden enviar también `precio_2` …
   `precio_6` (el precio 1 es `precio_venta`), así un artículo nuevo entra con
   todas sus tarifas en una sola llamada.

## Cargar / actualizar precios

`POST /prices` — hasta **1000** artículos por petición.

```json
{
  "precios": [
    {
      "referencia": "0003362",
      "precio_1": 41.09,
      "precio_2": 39.50,
      "precio_3": 37.95,
      "precio_4": 36.20,
      "precio_5": 34.90,
      "precio_6": 33.00
    },
    {
      "referencia": "0064919",
      "precio_1": 12.40,
      "precio_2": 11.80,
      "precio_3": 0,
      "precio_4": null
    },
    {
      "referencia": "0834499",
      "precio_5": 18.75
    }
  ]
}
```

| Campo | Tipo | Obligatorio | Descripción |
|-------|------|-------------|-------------|
| `referencia` | texto | sí | Referencia interna del artículo (la misma que en `POST /products`). |
| `precio_1` | número ≥ 0 | no | `pVenta1`. Precio de venta del artículo. No admite `null`. |
| `precio_2` … `precio_6` | número ≥ 0 / `null` | no | `pVenta2` … `pVenta6`. Precio fijo del artículo en esa tarifa. `0` o `null` **quitan** el precio de esa tarifa (el artículo vuelve a su precio de venta en ella). |

- Hay que enviar **al menos un precio** por artículo. Los precios que **no** se
  envían no se modifican.
- Los números pueden ir como número JSON (`39.5`) o como texto con punto o coma
  (`"39,50"`).
- Una misma `referencia` solo puede aparecer una vez por lote.

Respuesta:

```json
{
  "success": false,
  "code": "BATCH_WITH_ERRORS",
  "message": "1 de 3 elementos con error.",
  "total": 3,
  "actualizados": 1,
  "sin_cambios": 1,
  "errores": 1,
  "resultados": [
    {"indice": 0, "referencia": "0003362", "resultado": "actualizado", "id": 1234},
    {"indice": 1, "referencia": "0064919", "resultado": "sin_cambios", "id": 5678},
    {"indice": 2, "referencia": "XX-999", "resultado": "error",
     "mensaje": "No existe ningún artículo con la referencia 'XX-999': dalo de alta antes con la API de artículos."}
  ]
}
```

- `resultado`: `actualizado` (ha cambiado algún precio), `sin_cambios` o `error`.
- `id`: id del artículo (plantilla) en Odoo.
- Un elemento con error no impide que se guarden los demás del lote.

Errores por elemento (`mensaje`):

| Causa | Mensaje |
|-------|---------|
| Falta `referencia` | `El campo 'referencia' es obligatorio y no puede estar vacío.` |
| El artículo no existe | `No existe ningún artículo con la referencia '…': dalo de alta antes con la API de artículos.` |
| Referencia duplicada en Odoo | `Hay varios artículos con la referencia '…' en Odoo. …` |
| Referencia repetida en el lote | `La referencia '…' ya viene en el elemento N del lote.` |
| Precio no numérico (o `precio_1: null`) | `El campo 'precio_N' debe ser numérico.` |
| Precio negativo | `El campo 'precio_N' debe ser un número mayor o igual que 0.` |
| Ningún precio | `No se ha enviado ningún precio (precio_1 a precio_6).` |

## Precios en el alta / modificación de artículos

`POST /products` (API de artículos) acepta además `precio_2` … `precio_6`, con
las mismas reglas que arriba. El precio 1 es `precio_venta` (`precio_1` no se
admite en esta API).

```json
{
  "articulos": [
    {
      "referencia": "0485105",
      "nombre": "Pastillas de freno delanteras",
      "familia": "FRE.PAS",
      "precio_venta": 41.09,
      "precio_coste": 18.68,
      "porcentaje_iva": 21,
      "precio_2": 39.50,
      "precio_3": 37.95,
      "precio_4": 36.20,
      "precio_5": 34.90,
      "precio_6": 33.00
    }
  ]
}
```

## Consultas

`GET /pricelists` — las 6 tarifas:

```json
{
  "success": true, "code": "PRICELISTS_OK", "message": "Tarifas obtenidas correctamente.",
  "tarifas": [
    {"precio": 1, "clave": "precio_1", "id": 6, "nombre": "Precio 1", "activa": true},
    {"precio": 2, "clave": "precio_2", "id": 7, "nombre": "Precio 2", "activa": true}
  ]
}
```

`GET /prices?referencia=0003362` — precios de un artículo. Sin `referencia`,
lista paginada de todos (`limit`, por defecto 100 y máximo 1000; `offset`),
ordenada por referencia:

```json
{
  "success": true, "code": "PRICES_OK", "message": "Precios obtenidos correctamente.",
  "total": 1, "limit": 100, "offset": 0,
  "precios": [
    {"referencia": "0003362", "id": 1234, "precio_1": 41.09, "precio_2": 39.5,
     "precio_3": 37.95, "precio_4": 36.2, "precio_5": 34.9, "precio_6": null}
  ]
}
```

`null` = sin precio en esa tarifa (usa el precio de venta).

## En Odoo

- *Ventas > Productos > Tarifas*: «Precio 1» … «Precio 6». El botón **Artículos**
  de cada tarifa abre todas sus líneas, de GESTOOL y manuales, de 80 en 80, con
  búsqueda por artículo y filtros «Precios de GESTOOL» / «Reglas manuales». La
  pestaña de reglas de la ficha solo muestra las manuales: Odoo no la pagina y no
  puede cargar más de un millón de líneas. Los precios de un artículo se ven
  también en la pestaña **Precios** de su ficha.
- En cada tarifa se pueden añadir reglas propias (por categoría, globales…): se
  aplican a los artículos que no tienen precio de GESTOOL en esa tarifa.
- Si se edita a mano un precio de GESTOOL, la siguiente actualización desde
  GESTOOL lo sobrescribe.
