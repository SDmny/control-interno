# Migración desde los Excel actuales

Notas sacadas de los archivos de ejemplo (cortes ago–sep 2026, concentrado anual 2026 e informe financiero de agosto).
Los archivos reales **no** se suben al repo; las pruebas usan libros chiquitos con el mismo formato.

## Cortes Sucursales (`excel_cortes.py`)

- Una hoja por mes (`08`, `09`, ...). Fechas en la columna A desde la fila 4; la fila `Total` cierra los datos.
- Fila 3 = encabezados. Cada turno es un bloque de columnas que empieza con `"<Sucursal> Matutino|Vespertino"`:

| Encabezado en Excel | Campo en `registro_diario` |
|---|---|
| `Suc N Matutino` / `Vespertino` (el número bajo este encabezado es la venta) | `total_ventas` |
| `Efectivo Retirado` | `total_efectivo` |
| `Tarjeta Sant` / `Pago con Tarjeta` | `total_tarjeta` |
| `Vale Dif` (solo Suc 2) | `vale_diferencia` |
| `Salidas, Gastos o Caducados` | `salida_adicional` (puede ser negativo) |
| `Diferencia en corte` | se recalcula; solo se usa para comprobar |

- Fórmula del Excel: `Diferencia = -Venta + Efectivo + Tarjeta + Vale + Salidas`. Es la misma que la ERS, pero con **tarjeta** en lugar de transferencia. Se dejó `total_transferencia` por si se usa después.
- Muchas celdas son sumas de tickets (`=254+75`). Se lee el valor ya calculado, así que el archivo debe estar guardado desde Excel.
- `100 CD Matutino`: el `100` se guarda como `clave` de la sucursal. El CD solo registra venta y tarjeta (no hay efectivo ni diferencia), por eso tiene `tipo = CENTRO_DISTRIBUCION` y no debe generar faltantes.
- Columnas de resumen al final (`Total a depositar`, `Tarjeta Sant`, `Efvo recibido`, `Día`) no se importan: el programa las calcula.
- Al pie hay un cálculo de terminales (27 % de utilidad, 2.9 % de comisión, $232 × 8 terminales al mes). Quedó como parámetros en `configuracion_sistema` (`terminal_*`).

Comprobado con el archivo real: 915 cortes, 0 diferencias distintas a las del Excel, y los totales de agosto por turno cuadran al centavo con el concentrado.

## Concentrado de ventas anual (`excel_concentrado.py`)

- **Ventas por turno**: filas `CD`, `Suc 1 Mat`, `Suc 1 Ves`, ...; meses en dos mitades (Ene–Jun | Jul–Dic). Va a `venta_mensual_historica`, para los meses que no tienen cortes diarios.
- **Utilidad neta acumulada**: una fila por sucursal. Va a `utilidad_mensual`. En el Excel son números capturados a mano.
- **Ventas por sucursal** y **Porcentaje de utilidad**: son fórmulas, así que el programa las calcula. Las etiquetas de esas tablas tienen errores de copia (`Suc 2 Ves` en vez de `Suc 2`, y a la fórmula de `Suc 8` le falta enero); al calcularlas el programa se corrigen solas.

## Informe financiero (Word)

Por ahora es una portada con índice. Las secciones son:

1. Estado de Resultados
2. Informe de Ingresos: Analíticos de ventas, Cuentas por cobrar
3. Informe de Egresos: Gasto anual global, Gasto anual por sucursal, Cuentas por pagar
4. Otros informes: Sueldos y prestaciones al personal

Cuentas por cobrar, cuentas por pagar, gastos detallados y sueldos **no están en la ERS** ni en los Excel de ejemplo.

## Decisiones (entrevista y respuestas de SD)

- **CD es una sucursal más.** Entra en todos los totales. Si un corte del CD no tiene efectivo capturado, su diferencia sale negativa (igual que en el Excel).
- **Total a depositar** = ventas de todas las sucursales − tarjetas − vales − salidas, como en la fórmula del Excel. Al Excel le faltaban Suc 1, Suc 8 y CD; el programa los suma. Se revisará con el cliente en pruebas.
- **Utilidad** = ventas − costo de mercancía − gastos de operación, por sucursal y mes (`resultado_mensual`). El costo de mercancía se captura ya calculado.
- **Vale Dif** se queda como un campo más del corte (ajustes por errores de cajeros). Si después sobra, se quita o se fusiona.
- **Cajeros**: lista de nombres; se elige uno por corte de turno. No se asume su turno; la sucursal es solo preferencia para que salga primero al buscar. Se busca escribiendo (coincide en cualquier parte del nombre) y, si no existe, se registra al guardar el corte (`ui/widgets/selector_cajero.py`).
- **Umbral de faltantes**: variable, $1 por omisión. Los cortes migrados no generan tickets.
- **Faltantes** por día, sucursal, turno y cajero, con totales por quincena; los días del periodo se pueden elegir.
- **Datos que no vienen en los Excel pero sí en el informe** (cuentas por cobrar, cuentas por pagar, sueldos): son renglones de llenado (concepto, importe, nota) por mes en `dato_reporte`, solo para armar el informe.
- **Informe financiero**: `informes/informe_financiero.py` genera el Word usando como portada el .docx del cliente (configurable en `plantilla_informe`), cambiando mes, año y empresa, y agrega las secciones en el orden del índice.
- **Exportar**: `informes/exportar_excel.py` saca los cortes con el mismo formato del libro de cortes, con fórmulas, y se puede volver a importar.

## Pantalla Importar y exportar (bloque B)

- Se agregan uno o varios `.xlsx`; el programa reconoce si es libro de cortes, concentrado anual o plantilla de Control Interno (hoja `Instrucciones` con la versión).
- **Libro actual:** se importan las filas válidas y las que tienen error (fecha no válida, monto que no es número, venta, efectivo o tarjeta negativos) se listan y se pueden exportar a Excel.
- **Plantilla:** si tiene una sola fila con error o es de otra versión, se rechaza completa.
- **Columnas no reconocidas:** se muestran y se les asigna un campo (o "No importar"). El mapeo se guarda en `mapeo_importacion` y se usa con los demás archivos.
- **Cortes que ya existen** (misma sucursal, turno y fecha): se elige omitirlos o reemplazarlos; reemplazar pide confirmación.
- Todo se guarda en una sola transacción: si algo falla, no se modifica ningún registro.
- **Plantilla de catálogos** (`excel_catalogos.py`): hojas `Sucursales` (Clave, Nombre, Dirección, Activa), `Turnos` (Sucursal, Turno, Activo) y `Cajeros` (Nombre, Sucursal preferida, Activo); en `Instrucciones`, `Tipo de plantilla = Catálogos` y su versión. Cada registro se busca por nombre: si existe se actualiza y si no se da de alta; nada se borra y una celda vacía conserva el dato actual. Una fila con error rechaza el archivo completo. Se guarda antes que los cortes del mismo lote y deja un registro `IMPORTAR_CATALOGOS` en la bitácora.

## Reportes (bloque F)

- El informe trae tres gráficas: ventas del año por sucursal, ventas del mes por sucursal y turno, y ganancia neta por mes.
- Cuentas por cobrar y por pagar llevan fecha de vencimiento opcional; "Otros informes administrativos" es una sección nueva de solo texto (tema y detalle).
- Si al periodo le faltan ventas o costo y gastos de alguna sucursal, el Word lo dice al inicio y resalta esos meses. Los meses antes del primero con ventas del año no cuentan como faltantes.
