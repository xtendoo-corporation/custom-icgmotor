# ICG Motor - Consulta de precios y cruces

Asistente para consultar, para un cliente y un artículo, el precio del artículo
y de todos sus cruces en cada tarifa, y su stock propio y en Andel.

## Uso

*Inventario > Productos > Consulta de precios y cruces*:

1. Elige el **cliente** y el **artículo**.
2. Pulsa **Consultar**.

Después se puede pulsar **Actualizar** para repetir la consulta o **Nueva
consulta** para otro artículo (se mantiene el cliente).

## Qué muestra

* **Resumen del artículo**: tarifa del cliente, precio de venta, precio del
  cliente, stock en mano, stock disponible y stock total en Andel.
* **Artículo y cruces**: una fila para el artículo (resaltada) y otra para cada
  cruce. Los cruces son sus productos opcionales de venta y del TPV. Columnas:
  referencia, nombre y marca; precio de venta, precio del cliente y una columna
  por cada tarifa (lista de precios) de Odoo, con su nombre como cabecera; stock
  disponible (y en mano, opcional); stock de Andel en Sevilla, Málaga, Madrid,
  Barcelona y total.
* **Precios por tarifa**: el precio de cada artículo en cada tarifa, una fila por
  pareja, con la tarifa del cliente en negrita.

Las tarifas son todas las listas de precios activas, ordenadas como en Ventas,
también las que se creen más adelante. En la rejilla caben 8 columnas de tarifa;
si hay más, sus precios están en *Precios por tarifa*. El precio de cada tarifa es
el de 1 unidad hoy, aplicando sus reglas (por producto, categoría o generales).

## Stock de Andel

Al consultar se pregunta a la API de Andel (operación 50) por el artículo y cada
cruce cuya referencia interna sea numérica: el código interno de Andel. Es una
llamada por artículo, unos segundos en total. El resultado también queda guardado
en la pestaña *Andel* de cada producto.

Si Andel no responde, se muestran los precios igualmente con el último stock de
Andel conocido, y un aviso.
