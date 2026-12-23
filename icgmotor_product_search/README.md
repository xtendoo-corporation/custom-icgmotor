# ICG Motor - Búsqueda rápida de productos

Con más de 1,5 millones de artículos, la barra de búsqueda de las listas de
productos tardaba ~10 s en cada búsqueda.

## Por qué

El campo **Producto** de la búsqueda estándar combina referencia, nombre y
código de barras con `|` (OR). Aunque cada campo tiene su índice, PostgreSQL no
puede combinarlos a través de esas subconsultas y recorre la tabla entera.

## Qué cambia

* Las búsquedas de **Productos** (plantillas), **Variantes** y el **catálogo**
  de pedidos usan `display_name`, que Odoo resuelve como una UNION de consultas
  indexadas: nombre, referencia interna y código de barras.
* Se añade a esa búsqueda la coincidencia **parcial** del código de barras
  (a partir de 3 caracteres), que la búsqueda estándar tenía y `display_name`
  no. También se aplica al desplegable para elegir un producto.

Mismos resultados que la búsqueda estándar.

| Búsqueda en la lista de productos | Antes | Después |
|---|---|---|
| Una referencia (`RN7501851`) | 13 s | 0,03 s |
| `motor de arranque` | 10 s | 0,3 s |
| `filtro` (36.000 artículos) | 10 s | 2,3 s |

Medido en la base de icgmotor (1,55 M de plantillas), 23-12-2026.
