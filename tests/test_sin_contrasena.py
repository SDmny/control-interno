"""Primera fase: config.PEDIR_CONTRASENA apagado. El programa abre directo y no pide contraseña."""
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from control_interno import app as arranque
from control_interno import config
from control_interno.repos import empresa, sucursales
from control_interno.servicios import acceso, contrasenas, primer_uso, respaldos
from control_interno.ui import atajos
from control_interno.ui.acceso import DialogoAcceso
from control_interno.ui.asistente import AsistenteInicial
from control_interno.ui.modulos.cierre import MSG_PALABRA
from control_interno.ui.ventana_principal import VentanaPrincipal
from control_interno.ui.widgets.dialogo_contrasena import DialogoContrasena


@pytest.fixture
def ventana(qapp, con):
    empresa.guardar(con, "Farmacia")
    sucursales.crear(con, "CD")
    primer_uso.terminar(con)
    v = VentanaPrincipal(con)
    v.show()
    yield v
    v.close()


@pytest.mark.parametrize("ya_tenia", [False, True])
def test_abre_directo(qapp, con, monkeypatch, ya_tenia):
    """También en un equipo donde ya se había creado la contraseña, que se conserva."""
    monkeypatch.setattr(DialogoAcceso, "exec", lambda self: pytest.fail("pidió la contraseña"))
    monkeypatch.setattr(AsistenteInicial, "exec", lambda self: pytest.fail("abrió el asistente"))
    if ya_tenia:
        acceso.crear_contador(con, "Ana", "secreta123")
    primer_uso.terminar(con)
    assert arranque.iniciar_sesion(con) == (True, False)
    assert contrasenas.verificar_contador(con, "secreta123") is ya_tenia


def test_asistente_empieza_en_la_empresa(qapp, con, tmp_path):
    a = AsistenteInicial(con)
    a.show()
    assert a.paso == 2 and not a.btn_anterior.isEnabled()
    assert not a.lbl_pasos[0].isVisible() and a.lbl_pasos[1].text() == "1.  Empresa"
    a.anterior()
    assert a.paso == 2
    a.form_empresa.txt_nombre.setText("Farmacia")
    assert a.siguiente()
    a.txt_sucursal.setText("CD")
    assert a.siguiente()
    a.txt_carpeta.setText(str(tmp_path / "respaldos"))
    assert a.siguiente() and a.siguiente()
    assert a.result() == 1 and not primer_uso.requiere_asistente(con)


def test_no_se_bloquea(ventana):
    assert "Bloquear ahora" not in ventana.acciones
    assert not ventana.vigilante.temporizador.isActive()
    QTest.keyClick(ventana, Qt.Key_L, Qt.ControlModifier)
    assert ventana.centralWidget().isVisible()
    assert not any("contraseña" in a.accion for a in atajos.ATAJOS)


def test_perfil_sin_contrasena(ventana, monkeypatch):
    p = ventana.abrir_desde_menu("Perfil del contador")
    assert p.tarjeta_datos.isVisible() and not p.tarjeta_contrasena.isVisible()
    p.txt_nombre.setText("Ana")
    assert p.guardar_datos()
    assert acceso.nombre_contador(ventana.con) == "Ana"  # sale como "Elaboró" en los reportes
    assert not contrasenas.hay_contrasena(ventana.con)
    # Al volver a encender la contraseña, el asistente la pide y propone el nombre guardado.
    monkeypatch.setattr(config, "PEDIR_CONTRASENA", True)
    assert primer_uso.requiere_asistente(ventana.con)
    a = AsistenteInicial(ventana.con)
    assert a.paso == 1 and a.txt_nombre.text() == "Ana"


def test_guardar_perfil_conserva_la_contrasena(con):
    acceso.crear_contador(con, "Ana", "secreta123")
    acceso.actualizar_perfil(con, "Ana María")
    assert contrasenas.verificar_contador(con, "secreta123")


def test_restaurar_perfil_sin_contrasena_conserva_la_actual(con, tmp_path):
    acceso.actualizar_perfil(con, "Ana")
    viejo = respaldos.crear(con, tmp_path, "MANUAL")
    acceso.crear_contador(con, "Ana", "secreta123")
    respaldos.restaurar(con, viejo, carpeta_previo=tmp_path / "previo")
    assert contrasenas.verificar_contador(con, "secreta123")


def test_configuracion_sin_minutos_de_inactividad(ventana):
    p = ventana.abrir_desde_menu("Parámetros del sistema")
    assert p.txt_umbral.isVisible() and not p.spn_minutos.isVisible()
    assert p.guardar()


def test_cierre_se_confirma_con_la_palabra(ventana, monkeypatch):
    p = ventana.abrir_desde_menu("Cerrar ejercicio")

    def exec_(dialogo):
        dialogo.campo.setText("si")
        dialogo.accept()
        assert dialogo.lbl_error.text() == MSG_PALABRA and dialogo.result() == 0
        dialogo.campo.setText("cerrar")
        dialogo.accept()
        return dialogo.result()
    monkeypatch.setattr(DialogoContrasena, "exec", exec_)
    assert p.pedir_confirmacion_final()
