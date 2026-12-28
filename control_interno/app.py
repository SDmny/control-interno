"""Arranque: abre la base, aplica migraciones, el tema y muestra la ventana."""
import sys

from PySide6.QtWidgets import QApplication

from control_interno import NOMBRE_APP, __version__, config
from control_interno.config import ruta_bd
from control_interno.db import abrir_bd, hay_migraciones_pendientes, migrar, version_esquema
from control_interno.repos import cajeros, empresa, sucursales, turnos
from control_interno.servicios import acceso, contrasenas, primer_uso, respaldos
from control_interno.ui import errores, tema
from control_interno.ui.acceso import DialogoAcceso
from control_interno.ui.asistente import AsistenteInicial
from control_interno.ui.ventana_principal import VentanaPrincipal


CONTRASENA_DEMO = "prueba123"


def _datos_demo(con) -> None:
    """Solo para desarrollo (python main.py --demo): empresa, sucursales, turnos, cajeros y la
    contraseña "prueba123", sin pasar por el asistente."""
    if not contrasenas.hay_contrasena(con):
        acceso.crear_contador(con, "Contador de prueba", CONTRASENA_DEMO)
    if empresa.obtener(con):
        if not primer_uso.completo(con):
            primer_uso.terminar(con)
        return
    empresa.guardar(con, "Empresa de prueba")
    ids = [sucursales.crear(con, nombre, clave=clave)
           for nombre, clave in (("CD", "100"), ("Suc 1", "101"), ("Suc 2", "102"))]
    for turno in ("Matutino", "Vespertino"):
        turnos.crear_en_varias(con, ids, turno)
    for nombre, preferida in (("Ana López", ids[1]), ("Juan Pérez", None), ("Rosa Medina", ids[0])):
        cajeros.crear(con, nombre, preferida)
    primer_uso.terminar(con)


def iniciar_sesion(con) -> tuple[bool, bool]:
    """Asistente de primer uso (RF-03) o pantalla de acceso (RF-01).

    Sin contraseña (config.PEDIR_CONTRASENA) y con el asistente terminado, entra directo.
    Regresa (entró, abrir_migracion). Si cierra el asistente o la pantalla de acceso, no entra.
    """
    if primer_uso.requiere_asistente(con):
        asistente = AsistenteInicial(con)
        if not asistente.exec():
            return False, False
        return True, asistente.abrir_migracion
    if not config.PEDIR_CONTRASENA:
        return True, False
    return bool(DialogoAcceso(con).exec()), False


def respaldo_previo_a_migrar(con) -> None:
    """ERS 3.3.5: antes de actualizar el esquema de una base que ya tiene datos, se respalda."""
    if version_esquema(con) == 0 or not hay_migraciones_pendientes(con):
        return
    respaldos.crear(con, respaldos.carpeta_automatica(con), "PREVIO")


def ejecutar(argv: list[str] | None = None) -> int:
    argv = sys.argv if argv is None else argv
    if "--autoprueba" in argv:
        from control_interno.autoprueba import correr

        return correr(argv)
    app = QApplication(argv)
    app.setApplicationName(NOMBRE_APP)
    app.setApplicationVersion(__version__)
    app.setWindowIcon(tema.icono_app())
    tema.aplicar(app)
    errores.instalar()

    con = abrir_bd(ruta_bd())
    respaldo_previo_a_migrar(con)
    migrar(con)
    if "--demo" in argv:
        _datos_demo(con)

    entro, abrir_migracion = iniciar_sesion(con)
    if not entro:
        con.close()
        return 0
    ventana = VentanaPrincipal(con)
    ventana.show()
    if abrir_migracion:
        ventana.abrir_migracion()
    codigo = app.exec()  # al cerrar la ventana se hace el respaldo automático (RF-34)
    con.close()
    return codigo
