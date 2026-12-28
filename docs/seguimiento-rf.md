# Seguimiento por RF

Estado de cada requisito de la [ERS Control Interno (Rev. 4)](https://claude.ai/artifact/JFRyeJipw7DcfcY1fGeQMD) contra lo que hay en `main`.
Se actualiza en el mismo PR que mueve un RF de estado.

La ERS no tiene historias de usuario (HU); el seguimiento va por RF.

**Estados**

- **pendiente**: no hay nada, o solo la tabla en la base.
- **en curso**: ya hay lógica (repos, servicios, importación o informes) con pruebas, pero falta la pantalla o una parte del RF.
- **hecho**: el contador lo puede usar desde el programa y tiene pruebas.

Revisado el 27/12/2026: todos los RF hechos. Revisión contra la ERS, con los no funcionales, en [revision-ers.md](revision-ers.md).

## Lo que ya está (base)

| Qué | Dónde | PR |
|---|---|---|
| Esqueleto en capas `ui` / `servicios` / `repos`, arranque y ventana principal | `app.py`, `ui/ventana_principal.py` | 1 |
| Migraciones SQLite numeradas, montos en centavos, bitácora inmutable | `db/` | 1, 3 |
| Tema claro, barra lateral blanca, paleta como acento | `ui/tema.py`, `ui/estilos.qss` | 2 |
| Modelo de cortes, faltantes, resultados, ventas históricas, datos de reporte | `db/migraciones/002_cortes.sql` | 3 |
| Lectura de los Excel actuales (cortes y concentrado) | `importacion/` | 3 |
| Patrón de pantallas: `Pantalla` base, catálogo lista + formulario, combo de sucursales | `ui/modulos/base.py`, `ui/modulos/catalogo.py`, `ui/widgets/combo_sucursal.py` | 5 |
| Informe financiero en Word con la portada del cliente | `informes/informe_financiero.py` | 3 |
| Exportación de cortes a Excel con el formato del libro actual | `informes/exportar_excel.py` | 3 |
| Flujo de importación sin Qt: analizar, importar en una transacción, exportar errores | `importacion/proceso.py` | 6 |
| Plantilla de catálogos: escribir, validar contra la base y guardar (alta o actualización por nombre, con bitácora) | `importacion/excel_catalogos.py` | 13 |
| Captura del corte con su faltante en una transacción; campo de importe reutilizable | `repos/cortes.py`, `ui/widgets/campo_importe.py` | 7 |
| Paneles ajustables en ancho (barra lateral, lista y formulario) que recuerdan su tamaño | `ui/widgets/divisor.py` | 7 |
| Filtro de rango de fechas con mes anterior y siguiente; exportar a Excel la vista en pantalla | `ui/widgets/rango_fechas.py`, `informes/exportar_excel.exportar_vista()` | 8 |
| Matrices anuales (ventas totales, netas, % y gastos) calculadas al consultar; captura de gastos y estado de resultados por sucursal con cifras manuales marcadas | `repos/concentrado.py`, `repos/resultados.py`, `db/migraciones/004_estado_resultados.sql` | 9 |
| Abrir un mes del concentrado en Corte del mes desde otra pantalla (señal `abrir_periodo`) y ventana para capturar un importe | `ui/modulos/base.py`, `ui/widgets/dialogo_importe.py` | 9 |
| Tipos de reporte de la ERS (cuáles secciones lleva cada uno) y revisión de meses faltantes del periodo | `informes/secciones.py`, `repos/reportes.meses_faltantes()` | 10 |
| Gráficas (ventas por sucursal, por sucursal y turno, ganancia neta) que salen igual en el Word y en pantalla | `informes/graficas.py` | 10 |
| Tabla de captura tipo Excel (Enter pasa a la siguiente celda, renglón vacío al final, celdas inválidas en rojo) | `ui/widgets/tabla_llenado.py` | 10 |
| Respaldo `.ci-respaldo` (SQLite comprimida, cifrado AES-GCM opcional) con verificación al restaurar; respaldo previo antes de migrar el esquema | `servicios/respaldos.py`, `app.py` | 11 |
| Cierre hasta fin de mes: consulta `cierres.fecha_cerrada()` / `mes_cerrado()` y triggers que impiden tocar cortes cerrados | `repos/cierres.py`, `db/migraciones/006_cierre_respaldos.sql` | 11 |
| Contraseñas con scrypt, bloqueo por intentos guardado en la base y clave de recuperación; ventana para escribir una contraseña | `servicios/contrasenas.py`, `servicios/acceso.py`, `ui/widgets/dialogo_contrasena.py` | 11, 12 |
| Abrir un corte en Registro diario desde otra pantalla (señal `abrir_corte`) y eliminar cortes con confirmación | `ui/modulos/base.py`, `repos/cortes.eliminar()` | 8 |
| Arranque: asistente de primer uso o pantalla de acceso antes de la ventana principal; bloqueo por inactividad | `app.py`, `ui/asistente.py`, `ui/acceso.py`, `ui/widgets/inactividad.py` | 12 |
| Instalador de Windows (PyInstaller + Inno Setup), autoprueba del programa empaquetado, ícono y aviso de errores imprevistos con `errores.log` | `instalador/`, `autoprueba.py`, `ui/errores.py` | 15 |

## Tabla de RF

Prioridad según la ERS (Alta / Media).

| RF | Nombre | Prioridad | Bloque | Estado | Qué hay / qué falta |
|---|---|---|---|---|---|
| RF-01 | Acceso con contraseña local | Alta | G | hecho | Pantalla de acceso con la marca: Enter entra, “Contraseña incorrecta. Intente nuevamente.”, 5 fallos bloquean 1 minuto con cuenta regresiva (sigue al reabrir). “¿Olvidó su contraseña?” (Alt+O) restablece con la clave de recuperación y entrega una clave nueva. Hash con scrypt y sal aleatoria, nunca texto plano (la ERS ya dice scrypt). Bloqueo por inactividad según Configuración (15 min) y Configuración › Bloquear ahora (Ctrl+L). **Apagado en la primera fase** (`config.PEDIR_CONTRASENA`): el programa abre directo y no se bloquea. |
| RF-02 | Perfil del contador | Media | G | hecho | Empresa › Perfil del contador: nombre (obligatorio), correo y teléfono; cambiar contraseña con la actual y la nueva dos veces (“La contraseña actual no es correcta.”); nueva clave de recuperación (Ctrl+Shift+K). El nombre sale como “Elaboró” al final de los Word. Sin contraseña en la primera fase: solo se ven los datos. |
| RF-03 | Asistente de configuración inicial | Alta | G | hecho | Se abre mientras no haya contraseña o no se haya terminado: 1 contraseña y clave de recuperación (copiar o guardar en .txt), 2 empresa, 3 sucursales y turnos, 4 carpeta de respaldos (“No se puede escribir en la carpeta seleccionada. Elija otra.”), 5 abrir Importar y exportar (opcional). Si se cierra, continúa desde el último paso terminado. Todo con teclado (Enter, Alt+S, Alt+A, Ctrl+Enter). Sin contraseña en la primera fase: empieza en los datos de la empresa. |
| RF-04 | Datos de la empresa | Alta | A | hecho | Menú Empresa › Datos de la empresa: nombre, RFC validado (12 o 13), domicilio y logotipo (se guarda reducido en PNG). `FormularioEmpresa` queda listo para el asistente (RF-03). |
| RF-05 | Gestión de sucursales | Alta | A | hecho | Catálogos › Sucursales: alta con turnos iniciales (Matutino, Vespertino), edición, clave única (100 = CD), activar/desactivar y eliminar solo sin operaciones. |
| RF-06 | Gestión de turnos | Alta | A | hecho | Catálogos › Turnos: `repos/turnos.py`, alta en una o en todas las sucursales, renombrar, activar/desactivar, eliminar solo sin cortes. La lista sigue a la barra lateral. |
| RF-07 | Gestión de cajeros / responsables | Alta | A | hecho | Catálogos › Cajeros: nombre y sucursal preferida (sin turno), búsqueda con autocompletado, editar, activar/desactivar, eliminar solo sin cortes. |
| RF-08 | Menú principal y barra lateral de contexto | Alta | A | hecho | El menú abre Empresa, Catálogos, Cierre de ejercicio, Respaldos (Ctrl+B) y Configuración (Ctrl+,) con "Volver a los módulos"; la barra lateral se actualiza al cambiar sucursales. |
| RF-09 | Cierre de ejercicio contable | Alta | H | hecho | Menú Cierre de ejercicio: se cierra hasta el fin de un mes (no futuro, posterior al último cierre) con vista previa por sucursal y faltantes por atender. Advierte, pide confirmación, hace el respaldo previo (si falla: “No se pudo crear el respaldo previo…”) y guarda los totales en `ejercicio_cierre`; los cortes quedan archivados. Sin datos: “No existen datos registrados…”. Se confirma con la contraseña del contador (RF-01). En la primera fase, sin contraseña, se confirma escribiendo CERRAR. |
| RF-10 | Origen de operación | Alta | C | hecho | Pestaña Registro diario: sucursal de la barra lateral, turno activo y fecha (hoy por omisión, sin fechas futuras). Avisa al elegir un turno y fecha ya capturados y ofrece abrirlo. Un corte guardado se puede mover a otra fecha o turno con confirmación (Enter/S o Esc/N) y queda en la bitácora. Una fecha en o antes del último cierre se rechaza y el calendario no deja elegirla (RF-09). |
| RF-11 | Desglose por método de pago | Alta | C | hecho | Efectivo, tarjeta, transferencia y Vale Dif con `CampoImporte`: se marca en rojo al escribir un importe inválido o negativo (el vale sí acepta negativos). |
| RF-12 | Ventas totales y salidas adicionales | Alta | C | hecho | Venta total, salida adicional y concepto (obligatorio si la salida es mayor a $0; las salidas negativas del Excel se aceptan). |
| RF-13 | Diferencia en corte | Alta | C | hecho | Se recalcula al escribir y se pinta verde (cuadra), rojo (faltante) o azul (sobrante), en el formulario y en la lista del mes. |
| RF-14 | Responsable del registro | Media | C | hecho | Selector con autocompletado (los de la sucursal primero). Un nombre nuevo se registra solo si el corte se guarda; no acepta cajeros inactivos. |
| RF-15 | Tabla de registros diarios mensuales | Alta | D | hecho | Pestaña Corte del mes (`repos/corte_mes.py`): encabezado y fila de totales fijos, carga por bloques de 200 filas, aviso si no hay datos. |
| RF-16 | Vista y filtros del corte mensual | Alta | D | hecho | Abre en el último día registrado de todas las sucursales; Desde/Hasta, mes anterior/siguiente (Alt+←/→), Último día y Mes completo; al elegir una sucursal muestra su mes completo. "Rango de fechas inválido." Los meses cerrados se siguen consultando, pero no se editan ni se borran. |
| RF-17 | Vista de contexto empresa / sucursal | Alta | D | hecho | Vista general: filtro por sucursal y desglose por corte, día o sucursal. Sucursal: su mes con filtro por turno y desglose por corte, día o turno. Doble clic en un total muestra su detalle. |
| RF-18 | Columnas del corte del mes | Alta | D | hecho | Fecha, Sucursal / Turno, Cajero, Efectivo, Tarjeta, Transferencia, Vale Dif, Venta total, Salida adicional y Diferencia (con color); nulos como $ 0.00. Exportar la vista a Excel (Ctrl+E). |
| RF-19 | Tickets de faltantes automáticos | Media | C | hecho | Al guardar, si |diferencia| ≥ umbral se crea la incidencia Por atender en la misma transacción (`repos/cortes.py`). Al editar se ajusta el importe o se quita si ya cuadra y no se había atendido. |
| RF-20 | Concentrado de ventas totales por mes | Alta | E | hecho | Pestaña Concentrado anual › Ventas totales (`repos/concentrado.py`): enero a diciembre con total anual y fila de totales; en Vista general una fila por sucursal, en una sucursal su desglose por turno. Año sin operaciones: 12 meses en $0.00. Usa los cortes y, donde no hay, el histórico migrado. |
| RF-21 | Concentrado de ventas netas por mes | Alta | E | hecho | Ver › Ventas netas y Ventas netas (%). Venta neta = ventas − costo de mercancía − gastos de operación (confirmado el 27/12/2026); sin captura se muestra “—”. Porcentaje: en Sucursal sobre sus ventas; en Empresa, lo que aporta cada sucursal al neto. Divisor en cero: 0.00 %. |
| RF-22 | Captura y confirmación de gastos mensuales | Alta | E | hecho | Ver › Gastos de operación: doble clic (o Enter) en la celda captura el gasto; un mes anterior pide “Está modificando los gastos de un mes anterior. ¿Confirma esta acción?”, cancelar deja la celda igual, y queda en la bitácora. Las ventas netas se recalculan solas. |
| RF-23 | Totales y edición con advertencia en concentrado | Alta | E | hecho | Columna de total anual y fila de totales por mes; las celdas calculadas no se editan. Doble clic en un mes abre su Corte del mes y, si es anterior, advierte antes; un mes ya archivado muestra “Este mes pertenece a un ejercicio cerrado…”. Ya usa el cierre real (RF-09); gastos, estado de resultados y datos de reportes de un mes cerrado no se modifican. |
| RF-24 | Faltantes y sobrantes por día | Alta | D | hecho | Pestaña Faltantes de caja (`repos/faltantes.py`): fecha, sucursal, turno, cajero, importe con signo y color, tipo; filtros de fechas, quincenas, estado, tipo y sucursal; totales de faltantes, sobrantes y neto; exportar a Excel. |
| RF-25 | Control de estado de faltantes | Alta | D | hecho | Formulario al lado (o ventana con Ctrl+T) con estado y nota; reversible; cada cambio queda en la bitácora. "Ver el corte" lo abre en Registro diario. |
| RF-26 | Cambio de estado masivo | Media | D | hecho | Casillas (Espacio) o Ctrl/Shift + clic; confirma cuántas cambiarán; una transacción: si una falla no cambia ninguna. Ctrl+M / Ctrl+Shift+M. |
| RF-27 | Estado y filtro predeterminado en faltantes | Alta | D | hecho | Abre con Por atender del mes en curso; botón "Pendientes del mes" para regresar a esa vista. |
| RF-28 | Estado de resultados mensual | Alta | E | hecho | Pestaña Estado de resultados (solo Vista general; en una sucursal queda deshabilitada con el mensaje de la ERS): una fila por sucursal con ventas, costo, gastos, utilidad y %, igual que el Informe Financiero. “Generar documento” guarda el Word y deja registro en `estado_resultados` y `reportes_generados`. |
| RF-29 | Pre-llenado y confirmación de modificaciones | Alta | E | hecho | Ventas y utilidad llegan calculadas; al salir de la casilla alterada pregunta “Ha alterado un valor calculado automáticamente…”; sí = cifra manual (fondo turquesa claro, también en la tabla y en el Word), no = vuelve la calculada. “Restaurar” (Ctrl+R) quita las manuales. |
| RF-30 | Generador de reportes ejecutivos | Alta | F | hecho | Pestaña Reportes: tipo de reporte (informe financiero completo y los diez de la ERS), mes y año (Alt+←/→), “Generar reporte” (Ctrl+G) guarda lo capturado, pide dónde guardar, ofrece abrir el Word y lo registra en `reportes_generados`. El informe completo usa la portada del cliente (botón Portada…). Si faltan meses avisa con el mensaje de la ERS y el Word los lista al inicio y los resalta en amarillo. Tablas con encabezado ciruela claro y tres gráficas. Historial de documentos (Ctrl+H) con abrir documento o carpeta. |
| RF-31 | Formularios de datos para reportes | Alta | F | hecho | Al elegir el tipo se cargan sus pestañas de llenado (cuentas por cobrar y por pagar, sueldos, otros informes administrativos). Celdas tipo Excel con texto, fecha (dd/mm/aaaa) e importe; concepto vacío con datos = “Campo obligatorio”, se marca en rojo y no se guarda. Ctrl+S guarda todas las pestañas en una transacción, ligadas al mes; copiar del mes anterior (Ctrl+Shift+C); al cambiar de mes con cambios pregunta si se guardan. Campo de fecha nuevo (migración 005). |
| RF-32 | Importación y exportación con plantillas Excel | Alta | B | hecho | Pestaña Importar y exportar: exporta cortes por periodo, descarga plantilla vacía con instrucciones y versión, y al importar una plantilla con errores o de otra versión la rechaza completa. Plantilla de catálogos (Datos › Catálogos): hojas Sucursales, Turnos y Cajeros con listas desplegables; exportar la trae llena para corregir y reimportar. Al importar valida nombres obligatorios, repetidos, claves únicas, sucursales que existan y Sí/No; da de alta o actualiza por nombre, nunca borra, celda vacía conserva el dato y se guarda antes que los cortes del mismo lote. |
| RF-33 | Migración desde los Excel actuales | Alta | B | hecho | Varios archivos a la vez, vista previa con filas válidas y con error, columnas no reconocidas con mapeo guardado (`mapeo_importacion`), omitir o reemplazar cortes existentes, todo en una transacción, resumen y filas con error a Excel. |
| RF-34 | Respaldo y restauración local | Alta | H | hecho | Menú Respaldos: respaldar ahora a una carpeta o USB con contraseña opcional, historial, restaurar el seleccionado o un archivo (antes hace un respaldo de lo actual; archivo dañado o de otra aplicación: mensaje de la ERS y no se toca nada). Automático al cerrar el programa según la frecuencia (una vez al día por omisión), conserva los últimos 30. La barra de estado avisa tras 7 días sin respaldo manual. |
| RF-35 | Configuración y variables del sistema | Media | H | hecho | Menú Configuración: umbral de faltantes (negativo: mensaje de la ERS), carpeta, frecuencia y número de respaldos, días para el aviso, plantilla del informe y minutos de inactividad. Ctrl+S valida y aplica de inmediato, Esc descarta; cada cambio queda en la bitácora. El formato de moneda queda fijo en pesos ($ 1,234.50) como pide la ERS. |
| RF-36 | Atajos de teclado y pistas con Alt | Alta | todos | hecho | Pistas por niveles al soltar Alt (`ui/widgets/pistas.py`), F1 con la lista de atajos, Ctrl+1..7 para los módulos, Ctrl+Tab Empresa/Sucursal (Ctrl+Shift+Tab siguiente sucursal), Ctrl+E exportar vista, Ctrl+P generar; mapa único en `ui/atajos.py` (tabla en `proceso-desarrollo.md`). Menús con letra en cada opción (Alt+E, D = Datos de la empresa). |

## Fuera de la ERS (pedido del cliente)

| Qué | Bloque | Estado | Nota |
|---|---|---|---|
| Gráfica de ventas totales por sucursal en el informe | F | hecho | Ya sale en el Word. |
| Gráfica de ventas por sucursal y turno | F | hecho | En el Word (Analíticos de ventas) y en Reportes › Gráficas; con una sucursal elegida muestra solo esa. |
| Gráfica de ganancia neta | F | hecho | En el Word (Estado de Resultados) y en pantalla; los meses sin utilidad dicen “s/d”. Usa `resultados_mes()` / `utilidad_mensual`. |
| Secciones de llenado del informe (cuentas por cobrar y por pagar, sueldos) | F | hecho | Formulario en Reportes (RF-31); en el Word solo salen las columnas con datos. |

## Bloques y orden

| Orden | Bloque | RF | Por qué en este lugar |
|---|---|---|---|
| 1 | **A. Catálogos y menú** | RF-04 a RF-08 | Sin empresa, sucursales, turnos y cajeros no se puede capturar ni importar bien. Son pantallas sencillas y fijan el patrón de todas las demás. |
| 2 | **B. Importar y exportar** | RF-32, RF-33 | Es prioridad del cliente y la lógica ya está. Además mete los datos reales para probar todo lo que sigue. |
| 3 | **C. Registro diario** | RF-10 a RF-14, RF-19 | La captura de todos los días. Genera los faltantes. |
| 4 | **D. Corte del mes y faltantes** | RF-15 a RF-18, RF-24 a RF-27 | Consultas sobre lo capturado; las consultas ya existen. |
| 5 | **E. Concentrado y estado de resultados** | RF-20 a RF-23, RF-28, RF-29 | Gastos del mes y utilidad por sucursal. |
| 6 | **F. Reportes y gráficas** | RF-30, RF-31, gráficas | Pantalla del informe financiero, formularios de llenado y las dos gráficas que faltan. |
| 7 | **H. Respaldos, configuración y cierre** | RF-34, RF-35, RF-09 | Antes de dar el programa al cliente. RF-34 puede adelantarse en cuanto haya datos reales. |
| 8 | **G. Acceso y primer uso** | RF-01 a RF-03 | Al final para no meter la contraseña en cada prueba; el asistente reutiliza las pantallas del bloque A. |

Un PR por bloque (o por RF si el bloque crece). Al cerrar cada PR se cambia aquí el estado de sus RF.
