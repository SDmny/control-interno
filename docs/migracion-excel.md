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

## Lo que aclaró la entrevista

- **Total a depositar** = venta de todas las sucursales menos tarjetas. Al Excel le faltan Suc 1 y Suc 8: es un error de la fórmula. El programa suma todas (`repos/reportes.total_a_depositar`). Como en el Excel, también resta vales y salidas.
- **Utilidad** = ventas − costo de mercancía (inventario) − gastos de operación, por sucursal y por mes. Va en `resultado_mensual`; el cálculo está en `servicios/resultados.py`. `utilidad_mensual` queda solo para los datos históricos.
- **Umbral de faltantes**: variable, $1 por omisión. Ya estaba así (`umbral_faltante_centavos`). Los cortes migrados no generan tickets.
- **Faltantes** por día, sucursal, turno y **cajero**, con totales por quincena. La quincena (1–15 / 16–fin) es solo la sugerencia: los días se pueden elegir (`servicios/periodos.py`, `repos/reportes.faltantes_por`).
- **Gráficas**: ventas totales y ganancia neta, por sucursal y año y por sucursal y turno.

## Pendiente de confirmar

- ¿El CD entra en "total a depositar"? Por ahora no se suma.
- ¿El total a depositar resta también vales y salidas (como el Excel) o solo tarjetas (como se dijo en la entrevista)?
- Costo de mercancía: ¿se captura ya calculado o sale de inventario inicial + compras − inventario final? ¿Es por sucursal?
- ¿Qué es `Vale Dif` y por qué solo lo tiene Suc 2?
- Los Excel no tienen cajero. ¿Se empieza a capturar desde ahora (es necesario para los totales por cajero)?
- Secciones del informe Word que no están en la ERS (cuentas por cobrar y por pagar, gastos detallados, sueldos): ¿entran en esta versión?
