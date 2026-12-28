# Control Interno

Programa de escritorio para llevar la contabilidad interna de una empresa y sus sucursales.
Un solo usuario (el contador), sin internet, todo guardado en un archivo SQLite local.

Requisitos completos: [ERS Control Interno](https://claude.ai/artifact/JFRyeJipw7DcfcY1fGeQMD).
Avance por requisito: [docs/seguimiento-rf.md](docs/seguimiento-rf.md). Forma de trabajo: [docs/proceso-desarrollo.md](docs/proceso-desarrollo.md).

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

`python main.py --demo` crea una empresa, tres sucursales (CD, Suc 1, Suc 2) con turnos y cajeros de prueba si la base está vacía, sin pasar por el asistente de primer uso.

En esta primera fase el programa no pide contraseña. Para volver a pedirla, cambiar `PEDIR_CONTRASENA` a `True` en `control_interno/config.py`; las pruebas de ese modo siguen corriendo. Con `--demo` la contraseña es `prueba123`.

La base se guarda en `%APPDATA%\ControlInterno\control_interno.db`.
Para usar otra carpeta (por ejemplo, una base de pruebas): `set CONTROL_INTERNO_DATOS=C:\ruta`.

## Pruebas

```bat
pytest
```

## Armar el instalador de Windows

En Windows 10/11 de 64 bits con Python 3.12 o 3.13:

```bat
powershell -ExecutionPolicy Bypass -File instalador\compilar.ps1
```

Deja en `dist\` el archivo `ControlInterno-Instalador-<versión>.exe`. El script crea su propio entorno en `build\venv`,
empaqueta con PyInstaller (`instalador/ControlInterno.spec`), corre la autoprueba del programa empaquetado, descarga una
copia portátil de Inno Setup y arma el instalador (`instalador/ControlInterno.iss`). No instala nada en el equipo.

- Se instala para el usuario actual, sin pedir permisos de administrador.
- Al actualizar o desinstalar, la base y los respaldos de `%APPDATA%\ControlInterno` no se tocan.
- La versión sale de `control_interno/__init__.py`; súbela antes de entregar un instalador nuevo.
- `ControlInterno.exe --autoprueba resultado.txt` revisa una copia instalada con una base temporal.
- Un archivo nuevo que no sea `.py` se agrega también al `.spec` (una prueba lo exige).

## Estructura

```
main.py                     arranque
control_interno/
  app.py                    abre la base, migra, aplica el tema y muestra la ventana
  config.py                 rutas (AppData)
  autoprueba.py             revisión del programa ya empaquetado (--autoprueba)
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
      base.py               Pantalla base y tarjetas (seccion)
      catalogo.py           patrón lista + formulario (sucursales, turnos, cajeros)
    widgets/                piezas reutilizables (selector de cajero, combo de sucursales)
instalador/                 PyInstaller, Inno Setup, ícono y script para armar el .exe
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
- `003_catalogos.sql`: clave de sucursal única y orden de los turnos.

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

El estado de cada RF y el orden de trabajo están en [docs/seguimiento-rf.md](docs/seguimiento-rf.md).
