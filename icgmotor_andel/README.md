# ICG Motor - Conector Andel Automoción

Conexión con la API pública de Andel Automoción (manual del 01/09/2025).

**URL real: `https://portal.andelautomocion.com/api/andel`.** La URL que figura en
el manual (`https://pedidos.andelautomocion.com/pedidosweb/api/andel`) está
obsoleta: devuelve 404 por HTTPS y 503 por HTTP. La nueva URL se comprobó el
17/12/2026 con las credenciales de producción.

## Configuración

*Ajustes > Ajustes generales > Andel Automoción* (solo administradores):

* **URL API Andel**: por defecto la URL real (`portal.andelautomocion.com`).
* **Token público**: cabecera `Authorization: Bearer`. Lo facilita Andel.
* **Usuario / contraseña**: los de la tienda en Andel. Van en el JSON de cada operación.
* **Tiempo de espera**: segundos máximos de espera por llamada (por defecto 30).

El botón **Probar conexión** guarda los ajustes y hace una consulta de prueba.
Todas las llamadas quedan en *Compras > Andel > Registro de llamadas*, con la
contraseña oculta. Se borran a los 30 días (parámetro de sistema
`icgmotor_andel.log_retention_days`).

## Código interno de Andel

Es la **referencia interna** del producto en Odoo, sin los ceros a la izquierda
(`0483669` → `483669`). Los productos con referencia no numérica no se pueden
consultar por código interno.

## Consulta de stock y precio (op 50-54)

* **Producto**, pestaña *Andel*: botón *Consultar stock y precio en Andel* (op 50).
* **Lista de productos**: *Acción > Consultar stock y precio en Andel*, hasta 200
  productos a la vez (una llamada a Andel por producto).
* **Pedido de compra**: botón *Consultar Andel*, que consulta todos los
  productos del pedido. Las líneas muestran *Stock Andel* y *Neto Andel*.
* *Compras > Andel > Consultar artículo*: búsqueda libre por
  * código interno (op 50),
  * referencia en todas las marcas (op 53),
  * proveedor Andel + referencia (op 51),
  * proveedor TecDoc + referencia (op 54),
  * lista de `proveedor;referencia` (op 52, máx. 100 líneas).

Cada consulta guarda en el producto el **último resultado**:
* stock en Sevilla, Málaga, Madrid y Barcelona, y el total;
* precio, descuento y neto (`precio × (1 − dto/100)`);
* referencias, marca y proveedor preferente;
* fecha de la consulta.

Si Andel no devuelve el artículo, el producto queda como *No encontrado en Andel*
y su stock Andel se pone a 0.

La consulta **no modifica** el coste ni las tarifas de proveedor del producto.
Esos datos los envía GESTOOL.

## Pestañas de la ficha de producto

La pestaña *Andel* del producto tiene una subpestaña por cada consulta de la API.
Los datos de cada consulta se rellenan con lo que ya se sabe del producto (lo que
devolvió la op 50 y su categoría) y se pueden cambiar antes de consultar. No se
guardan en el producto. Si el producto aún no se ha consultado por código interno,
se hace primero esa consulta para conocer su referencia, proveedor y marca.

* **Código interno** (op 50): stock y precio, como antes.
* **Proveedor + referencia** (op 51).
* **Lista proveedor + referencia** (op 52): una pareja `proveedor;referencia` por línea.
* **Referencia** (op 53): artículos de todas las marcas con esa referencia.
* **TecDoc** (op 54): el número de proveedor de TecDoc hay que escribirlo, porque
  no es el de Andel.
* **Marcas y familias** (op 55): filtros opcionales de marca, familia 1 y familia 2.
  En negrita, la familia que coincide con la categoría del producto.
* **Tarifas** (op 60): busca el producto en las tarifas de Andel y muestra precio,
  descuento, neto, precio anterior, estado y sustituciones. Con *Nº tarifa* busca
  solo en esa.

Sin *Nº tarifa*, la pestaña *Tarifas* revisa como mucho 5 tarifas de la familia
del producto:

* primero las que tienen la misma familia 1 y familia 2;
* después las de la familia 1 sin familia 2;
* la familia se toma del código de la categoría (GESTOOL) o, si no lo tiene,
  de las familias de su marca en Andel (op 55).

En las pestañas de artículos (op 51 a 54), el resultado marca qué artículos existen
en Odoo y permite abrirlos. Esos productos también guardan el resultado como
última consulta. Cada consulta sustituye el resultado anterior de su pestaña.

## Pendiente

* Tarifas (op 60): sincronización masiva, y alta y actualización de productos.
* Históricos de albaranes y facturas (op 7, 8, 20 y 21).
