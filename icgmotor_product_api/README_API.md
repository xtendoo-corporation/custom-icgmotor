# API ICG Motor – Artículos y Familias

API JSON para que un programa externo consulte, cree y modifique **familias**
(categorías de producto) y **artículos** en Odoo.

## Conexión

- **URL base:** `https://<dominio-de-producción>/api/icgmotor/v1`
- **Autenticación:** token generado en Odoo, en *Ajustes > Técnico > API ICG Motor > Tokens de acceso*.
  Envíalo en cada petición con una de estas cabeceras:
  - `Authorization: Bearer <token>` (recomendada)
  - `X-API-Token: <token>`
- Las peticiones se ejecutan **con los permisos del usuario asignado al token**.
  Para dar de alta artículos y familias ese usuario necesita el permiso
  *Productos / Crear* y permisos de administrador de Inventario o Ventas.
- **Cuerpo y respuestas:** JSON en UTF-8 (`Content-Type: application/json`).

Todas las respuestas tienen esta forma:

```json
{"success": true, "code": "CODIGO", "message": "Texto legible", "...": "..."}
```

| HTTP | `code`             | Significado                                     |
|------|--------------------|-------------------------------------------------|
| 200  | `*_OK`             | Correcto                                        |
| 200  | `BATCH_WITH_ERRORS`| Lote procesado; algún elemento ha fallado       |
| 400  | `EMPTY_BODY`, `INVALID_JSON`, `INVALID_PAYLOAD`, `TOO_MANY_ITEMS`, `INVALID_PARAMETER` | Petición mal formada |
| 401  | `MISSING_TOKEN`, `INVALID_TOKEN` | Sin token, token incorrecto o archivado |
| 500  | `INTERNAL_ERROR`   | Error inesperado (ver *Registro de peticiones* en Odoo) |

Todas las peticiones quedan registradas en *Ajustes > Técnico > API ICG Motor >
Registro de peticiones* (se conservan 30 días; parámetro de sistema
`icgmotor_api.log_retention_days`).

## Test de conexión

`GET /connection/test`

```bash
curl -H "Authorization: Bearer $TOKEN" https://<dominio>/api/icgmotor/v1/connection/test
```

```json
{"success": true, "code": "CONNECTION_OK", "message": "Conexión validada correctamente.",
 "token": "Programa de gestión", "usuario": "API ICG", "compania": "INVERSIONES CAMACHO GESTION Y MOTOR S.L.",
 "base_de_datos": "andel"}
```

## Alta y modificación por lotes (familias y artículos)

Los `POST` funcionan como **alta o modificación** (*upsert*) según la clave de
cada elemento:

- Si no existe → se **crea**.
- Si existe → se **actualizan solo los campos enviados** (los que no se
  envían no se tocan).
- Si se envía igual que está → `sin_cambios`.

Cada elemento se procesa de forma independiente: un error en uno **no** impide
guardar los demás. Máximo **500 elementos** por petición.

Respuesta de un lote:

```json
{
  "success": false,
  "code": "BATCH_WITH_ERRORS",
  "message": "1 de 3 elementos con error.",
  "total": 3, "creados": 1, "actualizados": 1, "sin_cambios": 0, "errores": 1,
  "resultados": [
    {"indice": 0, "referencia": "282119", "resultado": "actualizado", "id": 10},
    {"indice": 1, "referencia": "NUEVO-1", "resultado": "creado", "id": 25},
    {"indice": 2, "referencia": "NUEVO-2", "resultado": "error",
     "mensaje": "No existe la familia con código 'XX'."}
  ]
}
```

### Familias

`POST /families`

| Campo          | Tipo         | Notas                                                         |
|----------------|--------------|---------------------------------------------------------------|
| `codigo`       | texto        | **Clave.** Código de la familia en el programa externo.        |
| `nombre`       | texto        | Obligatorio al crear.                                         |
| `codigo_padre` | texto / null | Código de la familia padre. `null` o `""` = familia raíz. La familia padre debe existir: envía las padres antes que las hijas (pueden ir en el mismo lote, en orden). |

```json
{
  "familias": [
    {"codigo": "01", "nombre": "Motor"},
    {"codigo": "0101", "nombre": "Filtros", "codigo_padre": "01"}
  ]
}
```

`GET /families` → lista todas las familias. Filtro opcional `?codigo=01`.

```json
{"success": true, "code": "FAMILIES_OK", "total": 1, "familias": [
  {"id": 5, "codigo": "0101", "nombre": "Filtros", "nombre_completo": "Motor / Filtros",
   "codigo_padre": "01", "fecha_modificacion": "2026-12-09 10:00:00"}]}
```

En Odoo el código se ve y se puede editar en la ficha de la categoría de
producto (campo *Código externo*), lo que permite enlazar familias que ya
existían en Odoo antes de la integración.

### Artículos

`POST /products`

| Campo               | Tipo          | Notas                                                    |
|---------------------|---------------|----------------------------------------------------------|
| `referencia`        | texto         | **Clave.** Referencia interna del artículo en Odoo.      |
| `nombre`            | texto         | Obligatorio al crear.                                    |
| `codigo_barras`     | texto / null  | EAN. Debe ser único en Odoo. `null` lo borra.            |
| `familia`           | texto         | `codigo` de una familia existente.                       |
| `tipo`              | texto         | `almacenable` (controla stock), `consumible` o `servicio`. Si no se envía al crear: `consumible`. |
| `precio_venta`      | número        | Precio de venta sin IVA.                                 |
| `precio_coste`      | número        | Coste.                                                   |
| `porcentaje_iva`    | número / null | 21, 10, 4, 0… Se asigna el impuesto de venta de ese % (de *bienes* o *servicios* según el tipo de artículo). `null` deja el artículo sin IVA de venta. Si no se envía al crear, se aplica el IVA por defecto de la compañía. |
| `descripcion_venta` | texto / null  | Descripción para documentos de venta.                    |
| `activo`            | true/false    | `false` archiva el artículo (equivalente a darlo de baja). `true` lo reactiva. |
| `disponible_venta`  | true/false    | Puede venderse.                                          |
| `disponible_compra` | true/false    | Puede comprarse.                                         |
| `disponible_tpv`    | true/false    | Aparece en el TPV.                                       |

Los números pueden enviarse como número JSON (`12.5`) o texto (`"12,5"`).

```json
{
  "articulos": [
    {
      "referencia": "282119",
      "nombre": "09250 REGULADOR EFEL",
      "codigo_barras": "8400000000017",
      "familia": "0101",
      "tipo": "almacenable",
      "precio_venta": 41.09,
      "precio_coste": 18.68,
      "porcentaje_iva": 21,
      "disponible_tpv": true
    },
    {"referencia": "282121", "precio_venta": 3.60},
    {"referencia": "OBSOLETO-1", "activo": false}
  ]
}
```

`GET /products` → lista paginada de artículos activos.

| Parámetro            | Notas                                                     |
|----------------------|-----------------------------------------------------------|
| `referencia`         | Filtra por referencia exacta.                             |
| `familia`            | Filtra por código de familia.                             |
| `modificado_desde`   | `AAAA-MM-DD HH:MM:SS` en **UTC**. Para sincronizaciones incrementales. |
| `incluir_archivados` | `1` para incluir los artículos archivados.                |
| `limit` / `offset`   | Paginación (por defecto 100, máximo 1000).                |

```json
{"success": true, "code": "PRODUCTS_OK", "total": 1, "limit": 100, "offset": 0,
 "articulos": [{
   "id": 10, "referencia": "282119", "nombre": "09250 REGULADOR EFEL",
   "codigo_barras": null, "familia": "0101", "familia_nombre": "Motor / Filtros",
   "tipo": "almacenable", "precio_venta": 41.09, "precio_coste": 18.68,
   "porcentaje_iva": 21.0, "impuestos_venta": ["21% B"], "descripcion_venta": null,
   "activo": true, "disponible_venta": true, "disponible_compra": true,
   "disponible_tpv": true, "fecha_modificacion": "2026-12-04 13:19:05"}]}
```

## Ejemplo con curl

```bash
curl -X POST https://<dominio>/api/icgmotor/v1/products \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"articulos": [{"referencia": "TEST-1", "nombre": "Artículo de prueba", "precio_venta": 10}]}'
```
