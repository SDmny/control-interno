# Revisión de la ERS contra el programa

Revisión del 27/12/2026 de la [ERS Control Interno (Rev. 4)](https://claude.ai/artifact/JFRyeJipw7DcfcY1fGeQMD).

**Cómo se revisó.** Los RF se cotejaron con la [tabla de seguimiento](seguimiento-rf.md) y las pruebas automáticas, y se
buscó en el código cada mensaje que la ERS pide mostrar. Los requisitos no funcionales se revisaron en el código y los
tiempos se midieron. No sustituye la prueba manual con el cliente.

## Diferencias menores o ya decididas

| Apartado | ERS | Programa |
|---|---|---|
| 3.1.1, RF-08 | Barra lateral ciruela oscuro | Barra blanca, la paleta solo como acento |
| RF-07, RF-14 | Cajero con sucursal asignada | Lista de nombres; la sucursal es solo preferencia |
| RF-11, RF-13, RF-18 | Efectivo y transferencia | Además Tarjeta y Vale Dif, que también entran en la diferencia |
| RF-12 | Salida adicional mayor o igual a cero | Acepta negativas, como el Excel del cliente |
| RF-21 | Venta neta = ventas − gastos | Ventas − costo de mercancía − gastos. Decidido el 27/12/2026; la ERS ya se corrigió |
| RF-22 | Tabla `gastos_mensuales` | `resultado_mensual`, con costo y gastos juntos |
| 3.1.1 | Asterisco rojo en los campos obligatorios | Asterisco del color del texto (detalle visual, sin corregir) |
| 3.3.2 | Cifrado de la base (SQLCipher) opcional | No existe; los respaldos sí se pueden cifrar. Decidido el 27/12/2026: fuera de esta versión; la ERS ya se corrigió |
| RF-35 | Formato de moneda configurable | Fijo en pesos |
| RF-01, 3.3.2 | Contraseña al abrir y tras inactividad | Apagada en la primera fase (decidido el 28/12/2026): `PEDIR_CONTRASENA` en `config.py`. El cierre se confirma escribiendo CERRAR |

## Requisitos no funcionales

Medidas en un contenedor Linux de 4 núcleos, con 219,600 cortes (20 sucursales, 3 turnos, 10 años). Falta medirlas en un
equipo con el hardware mínimo de la ERS (doble núcleo a 2.0 GHz, 4 GB).

| Requisito | Resultado |
|---|---|
| Operaciones en menos de 1 s | Cumple: cambiar de módulo 0.11 s o menos, cambiar de sucursal 0.26 s, actualizar todas las pantallas tras guardar 0.40 s |
| 5,000 registros de Excel en menos de 5 s | Cumple: 5,110 cortes se exportan en 0.43 s y se leen e importan en 0.35 s |
| Barra de progreso en la migración | Faltaba; agregada |
| Contraseña con scrypt, 5 intentos, bloqueo por inactividad | Hecho y probado, pero apagado en la primera fase |
| Bitácora inmutable, llaves foráneas, WAL | Cumple |
| Sin pérdida de captura ante un error | Los errores previstos ya se avisaban. Uno imprevisto, o un Excel abierto al exportar, no avisaba nada en el programa instalado; ahora avisa, conserva la pantalla y guarda el detalle en `errores.log` |
| Respaldo antes de migrar el esquema | Cumple |
| Colores centralizados | Cumple (`ui/tema.py` y `estilos.qss`) |
| Ventana en 1366 × 768 | Reportes y Estado de resultados la hacían más alta que el espacio disponible; corregido y ahora lo revisa la autoprueba |
| Tasa de fallas (1 menor cada 500 horas) | No se puede comprobar hasta que el cliente lo use |
| Licencia LGPLv3 de Qt | Cumple: Qt va como bibliotecas aparte y se incluye `LICENCIAS.txt` |
| Instalador `.exe` sin instalar Python | Probado el 27/12/2026 en Windows 11 (instalar, autoprueba, desinstalar): 55 MB, ocupa 193 MB. Falta un equipo sin Python y Windows 10 |
| Arranque en menos de 5 s | Por comprobar. En Windows 11 la autoprueba completa, que hace más que abrir el programa, tardó 9.3 s la primera vez y 5.1 s la segunda |
