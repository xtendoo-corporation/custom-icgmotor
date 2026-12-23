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
* Se añade a esa búsqueda la coincidencia **parcial** del código de barras,
  que la búsqueda estándar tenía y `display_name` no, **a partir de 8
  caracteres**. Con menos no compensa: casi todos los EAN españoles empiezan
  por `8435`, que casaba con ~190.000 artículos (10 s). El código de barras
  completo se encuentra siempre. También se aplica al desplegable para elegir
  un producto.

Mismos resultados que la búsqueda estándar.

Búsqueda en la lista de productos, antes y después:

* Una referencia (`RN7501851`): de 13 s a 0,1 s.
* `motor de arranque`: de 10 s a 0,6 s.
* `bosch`: de 10 s a 0,4 s.
* `filtro` (36.000 artículos): de 10 s a ~2 s; el resto es ordenar tantos
  resultados.

Medido en la base de icgmotor (1,55 M de plantillas), 23-12-2026.
