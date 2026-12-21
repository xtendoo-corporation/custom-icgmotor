# ICG Motor - Importador de cruces

Importa desde Excel las equivalencias entre marcas (cruces) y las guarda como
**productos opcionales** del producto. Sustituye al importador de GESTOOL
`ArticulosCruces.prg`, que las grababa en la tabla ARTALT.

## Uso

*Inventario > Productos > Importador de cruces* (responsables de inventario):

1. Selecciona el fichero Excel (.xls o .xlsx).
2. **Comprobar**: analiza el fichero sin modificar ningún producto y muestra el
   resumen y los códigos que no existen en Odoo.
3. **Importar**: añade los cruces.

## Formato del Excel

Es el de las equivalencias de Andel, por ejemplo `equANDAPAS-TODAS.xls`:

* una fila de cabecera con un bloque de columnas por marca: `COD.INT`,
  `REF.PROV`, `REF.ANDEL` y `FAMILIA`;
* encima de cada `COD.INT`, el nombre de la marca;
* debajo, una fila por artículo con sus equivalentes en cada marca.

La cabecera se busca en las 10 primeras filas, así que puede haber más o menos
marcas, y en cualquier orden.

## Qué hace

* `COD.INT` es el código interno de Andel, que en Odoo es la **referencia
  interna** del producto. Si Excel ha quitado los ceros a la izquierda, se
  vuelven a poner (`3362` → `0003362`).
* Todos los productos de una misma fila que existen en Odoo quedan como
  productos opcionales unos de otros, en *Ventas > Productos opcionales* y en
  *Punto de venta > Productos opcionales* (el TPV los sugiere al añadir el
  artículo).
* Solo **añade**: nunca quita un producto opcional que ya exista. Importar dos
  veces el mismo fichero no duplica nada.
* Los códigos que no existen en Odoo se listan en *Códigos no encontrados* con su
  fila, marca, referencia de proveedor y familia. Esos artículos no se crean.

Los cruces se graban directamente en las tablas de la relación, sin pasar por la
escritura del producto. Así son miles de filas en unos segundos y no se bloquean
los productos que GESTOOL está actualizando a la vez.

## Ficha del producto

Los productos opcionales se muestran como una **rejilla a todo el ancho**, en
lugar de etiquetas, en:

* la pestaña *Ventas*, sección *Ventas adicionales y cruzadas*;
* la pestaña *Punto de venta*, sección *Ventas adicionales y cruzadas*.

Las columnas son referencia interna, nombre, categoría, precio de venta y stock
disponible. Código de barras, coste y unidad se pueden activar desde el menú de
columnas opcionales. *Agregar una línea* abre el buscador de productos, y la
papelera de cada fila quita el cruce sin borrar el producto.
