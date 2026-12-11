"""Arranque: abre la base, aplica migraciones, el tema y muestra la ventana."""
import sys

from PySide6.QtWidgets import QApplication

from control_interno import NOMBRE_APP, __version__
from control_interno.config import ruta_bd
from control_interno.db import abrir_bd, migrar
from control_interno.repos import empresa, sucursales
from control_interno.ui import tema
from control_interno.ui.ventana_principal import VentanaPrincipal


def _datos_demo(con) -> None:
    """Solo para desarrollo (python main.py --demo): empresa y sucursales de ejemplo."""
    if empresa.obtener(con):
        return
    empresa.guardar(con, "Empresa de prueba")
    for nombre in ("Centro", "Norte", "Sur"):
        sucursales.crear(con, nombre)


def ejecutar(argv: list[str] | None = None) -> int:
    argv = sys.argv if argv is None else argv
    app = QApplication(argv)
    app.setApplicationName(NOMBRE_APP)
    app.setApplicationVersion(__version__)
    tema.aplicar(app)

    con = abrir_bd(ruta_bd())
    migrar(con)
    if "--demo" in argv:
        _datos_demo(con)

    # TODO: pantalla de acceso (RF-01) y asistente de primer uso (RF-03) antes de esto.
    ventana = VentanaPrincipal(con)
    ventana.show()
    codigo = app.exec()
    # TODO: respaldo automático al cerrar (RF-34).
    con.close()
    return codigo
