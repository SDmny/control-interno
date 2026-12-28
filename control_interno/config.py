"""Rutas y ajustes fijos del programa."""
import os
from pathlib import Path

# Primera fase (decisión del 28/12/2026): el programa abre directo, sin contraseña del contador.
# Con True vuelve todo lo de RF-01: pantalla de acceso, contraseña en el asistente, bloqueo por
# inactividad y contraseña para cerrar un periodo. Las contraseñas ya creadas se conservan.
PEDIR_CONTRASENA = False


def carpeta_datos() -> Path:
    """Carpeta donde vive la base de datos (AppData\\ControlInterno en Windows).

    Se puede cambiar con la variable de entorno CONTROL_INTERNO_DATOS (útil para pruebas).
    """
    propia = os.environ.get("CONTROL_INTERNO_DATOS")
    if propia:
        base = Path(propia)
    elif os.name == "nt":
        base = Path(os.environ.get("APPDATA", Path.home())) / "ControlInterno"
    else:
        base = Path.home() / ".control-interno"
    base.mkdir(parents=True, exist_ok=True)
    return base


def ruta_bd() -> Path:
    return carpeta_datos() / "control_interno.db"
