"""Arranque: abre la base, aplica migraciones, el tema y muestra la ventana."""
import sys

from PySide6.QtWidgets import QApplication

from control_interno import NOMBRE_APP, __version__
from control_interno.config import ruta_bd
from control_interno.db import abrir_bd, hay_migraciones_pendientes, migrar, version_esquema
from control_interno.repos import cajeros, empresa, sucursales, turnos
from control_interno.servicios import respaldos
from control_interno.ui import tema
from control_interno.ui.ventana_principal import VentanaPrincipal


def _datos_demo(con) -> None:
    """Solo para desarrollo (python main.py --demo): empresa, sucursales, turnos y cajeros."""
    if empresa.obtener(con):
        return
    empresa.guardar(con, "Empresa de prueba")
    ids = [sucursales.crear(con, nombre, clave=clave)
           for nombre, clave in (("CD", "100"), ("Suc 1", "101"), ("Suc 2", "102"))]
    for turno in ("Matutino", "Vespertino"):
        turnos.crear_en_varias(con, ids, turno)
    for nombre, preferida in (("Ana López", ids[1]), ("Juan Pérez", None), ("Rosa Medina", ids[0])):
        cajeros.crear(con, nombre, preferida)


def respaldo_previo_a_migrar(con) -> None:
    """ERS 3.3.5: antes de actualizar el esquema de una base que ya tiene datos, se respalda."""
    if version_esquema(con) == 0 or not hay_migraciones_pendientes(con):
        return
    respaldos.crear(con, respaldos.carpeta_automatica(con), "PREVIO")


def ejecutar(argv: list[str] | None = None) -> int:
    argv = sys.argv if argv is None else argv
    app = QApplication(argv)
    app.setApplicationName(NOMBRE_APP)
    app.setApplicationVersion(__version__)
    tema.aplicar(app)

    con = abrir_bd(ruta_bd())
    respaldo_previo_a_migrar(con)
    migrar(con)
    if "--demo" in argv:
        _datos_demo(con)

    # TODO: pantalla de acceso (RF-01) y asistente de primer uso (RF-03) antes de esto.
    ventana = VentanaPrincipal(con)
    ventana.show()
    codigo = app.exec()  # al cerrar la ventana se hace el respaldo automático (RF-34)
    con.close()
    return codigo
