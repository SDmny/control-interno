"""Errores que ninguna pantalla atrapó (ERS 3.3.3).

En el programa instalado no hay consola: sin esto, un error dentro de un botón pasaría sin
que el contador se entere. Aquí se le avisa, se guarda el detalle en errores.log (carpeta de
datos) y el programa sigue abierto con lo que ya estaba escrito en la pantalla.
"""
import logging
import sys
import traceback
from logging.handlers import RotatingFileHandler
from pathlib import Path

from PySide6.QtWidgets import QApplication, QMessageBox

from control_interno import NOMBRE_APP, __version__
from control_interno.config import carpeta_datos

NOMBRE_REGISTRO = "errores.log"


def ruta_registro() -> Path:
    return carpeta_datos() / NOMBRE_REGISTRO


def mensaje(error: BaseException) -> str:
    """Texto para el contador según el tipo de error."""
    if isinstance(error, PermissionError):
        archivo = f" «{Path(error.filename).name}»" if error.filename else ""
        return (f"No se pudo guardar el archivo{archivo}. Si está abierto en Excel o Word, "
                "ciérrelo e intente de nuevo.")
    if isinstance(error, OSError):
        return f"No se pudo leer o guardar el archivo: {error.strerror or error}"
    return ("Ocurrió un error inesperado y la acción no se completó. Lo que está escrito en la "
            f"pantalla se conserva; intente de nuevo.\n\nEl detalle quedó en {ruta_registro()}")


def anotar(error: BaseException) -> None:
    """Agrega el error a errores.log (máximo 500 KB y un archivo anterior)."""
    try:
        manejador = RotatingFileHandler(ruta_registro(), maxBytes=500_000, backupCount=1,
                                        encoding="utf-8")
    except OSError:  # disco lleno o sin permisos: al menos se muestra el aviso
        return
    manejador.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    detalle = "".join(traceback.format_exception(error))
    try:
        manejador.emit(logging.LogRecord(NOMBRE_APP, logging.ERROR, "", 0,
                                         f"v{__version__}\n{detalle}", None, None))
    finally:
        manejador.close()


def atender(tipo, error, rastro) -> None:
    """Reemplazo de sys.excepthook."""
    if issubclass(tipo, KeyboardInterrupt):
        sys.__excepthook__(tipo, error, rastro)
        return
    anotar(error)
    if sys.stderr is not None:  # en desarrollo también sale en la consola
        sys.__excepthook__(tipo, error, rastro)
    if QApplication.instance() is not None:
        QMessageBox.warning(QApplication.activeModalWidget() or QApplication.activeWindow(),
                            NOMBRE_APP, mensaje(error))


def instalar() -> None:
    sys.excepthook = atender
