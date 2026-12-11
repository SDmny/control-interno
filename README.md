# Control Interno

Programa de escritorio para llevar la contabilidad interna de una empresa y sus sucursales.
Un solo usuario (el contador), sin internet, todo guardado en un archivo SQLite local.

Requisitos completos: [ERS Control Interno](https://claude.ai/artifact/JFRyeJipw7DcfcY1fGeQMD).

## Stack

- Python 3.12 + PySide6 (Qt 6)
- SQLite (archivo local, llaves foráneas activadas, modo WAL)
- openpyxl (Excel) y python-docx (Word)
- PyInstaller para el `.exe` de Windows 10/11

## Correr en desarrollo

```bat
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
python main.py
```

`python main.py --demo` crea una empresa y tres sucursales de prueba si la base está vacía.

La base se guarda en `%APPDATA%\ControlInterno\control_interno.db`.
Para usar otra carpeta (por ejemplo, una base de pruebas): `set CONTROL_INTERNO_DATOS=C:\ruta`.

## Pruebas

```bat
pytest
```

## Armar el .exe

```bat
pyinstaller --noconfirm --windowed --name "ControlInterno" ^
  --add-data "control_interno\ui\estilos.qss;control_interno\ui" ^
  --add-data "control_interno\db\migraciones;control_interno\db\migraciones" ^
  main.py
```

Queda en `dist\ControlInterno\`.

## Estructura

```
main.py                     arranque
control_interno/
  app.py                    abre la base, migra, aplica el tema y muestra la ventana
  config.py                 rutas (AppData)
  db/
    conexion.py             conexión SQLite con PRAGMAs
    esquema.py              aplica migraciones en orden
    migraciones/NNN_*.sql   un archivo por cambio de esquema
  importacion/              lectores de los Excel actuales (ver docs/migracion-excel.md)
  informes/                 informe financiero en Word y exportación de cortes a Excel
  repos/                    acceso a datos (solo SQL)
  servicios/                reglas de negocio puras (sin Qt), con pruebas
  ui/
    tema.py                 paleta y carga de estilos
    estilos.qss             hoja de estilos (colores como @nombre)
    ventana_principal.py    menú, barra lateral, pestañas, barra de estado
    modulos/                una pantalla por módulo
tests/                      pytest
```

Capas: `ui` llama a `servicios` y `repos`; `servicios` no importa nada de Qt.

## Base de datos

- Montos en **centavos** (enteros), nunca flotantes.
- Para cambiar el esquema, agrega `db/migraciones/002_algo.sql`. No edites una migración que ya se usó.
- La versión aplicada vive en `configuracion_sistema` (`version_esquema`).
- `001_base.sql` trae: `configuracion_sistema`, `usuario_local`, `empresa` (un solo registro),
  `sucursal`, `turno`, `cajero`, `bitacora` (no se puede editar ni borrar) e `historial_respaldos`.
- `002_cortes.sql` trae: `registro_diario` (la diferencia es columna calculada), `faltantes_caja`,
  `resultado_mensual`, `venta_mensual_historica`, `utilidad_mensual`, `dato_reporte`,
  `reportes_generados` y `mapeo_importacion`; además rehace `cajero` (sucursal solo como preferencia).

## Paleta

| Uso | Hex |
|---|---|
| Ciruela (menú, botones, encabezados) | `#6B2A5F` |
| Ciruela oscuro (barra lateral) | `#3E1638` |
| Ciruela claro (fondos suaves, selección) | `#F3E6F0` |
| Turquesa (activo, pestañas) | `#30C9C0` |
| Turquesa oscuro (enlaces) | `#0E7C78` |
| Turquesa claro (totales, avisos) | `#DDF7F5` |
| Texto | `#2B2330` |
| Cuadra / faltante / sobrante | `#1E7B34` / `#B3261E` / `#1D5FB4` |

Los colores solo se cambian en `ui/tema.py`.

## Qué falta

Todo lo que dice "Pendiente" en pantalla. Orden sugerido:

1. Acceso con contraseña y asistente de primer uso (RF-01, RF-03)
2. Catálogos: empresa, sucursales, turnos, cajeros (RF-04 a RF-07)
3. Registro diario (RF-10 a RF-14)
4. Respaldos automáticos (RF-34)
5. Corte del mes, faltantes, concentrado anual
6. Migración desde Excel, reportes Word/Excel
