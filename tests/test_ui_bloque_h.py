"""Pantallas del bloque H: Respaldos (RF-34), Configuración (RF-35) y Cierre de ejercicio (RF-09),
manejadas como lo haría el contador, con ratón y con teclado."""
from datetime import date

import pytest
from PySide6.QtCore import QDate, Qt
from PySide6.QtTest import QTest

from control_interno.repos import cierres, configuracion, cortes
from control_interno.servicios import acceso, respaldos
from control_interno.servicios.periodos import mover_mes, rango_mes
from control_interno.ui.modulos import base
from control_interno.ui.modulos.cierre import MSG_CONTRASENA, MSG_SIN_CONTRASENA, PantallaCierre
from control_interno.ui.modulos.configuracion import PantallaConfiguracion
from control_interno.ui.modulos.registro_diario import RegistroDiario
from control_interno.ui.modulos.respaldos import MSG_NO_COINCIDE, PantallaRespaldos
from control_interno.ui.ventana_principal import VentanaPrincipal
from control_interno.ui.widgets.dialogo_contrasena import DialogoContrasena

from .datos_bloque_d import cargar

HOY = date.today()
ANTERIOR = mover_mes(HOY, -1)
FIN_ANTERIOR = rango_mes(ANTERIOR)[1]


@pytest.fixture
def ventana(qapp, con, tmp_path):
    configuracion.escribir(con, "carpeta_respaldos", str(tmp_path / "auto"))
    b = cargar(con, HOY.year, HOY.month)
    v = VentanaPrincipal(con)
    v.b = b
    v.tmp = tmp_path
    yield v
    v.close()


@pytest.fixture
def visible(qapp, ventana):
    ventana.show()
    ventana.activateWindow()
    qapp.processEvents()
    return ventana


def _respuestas(monkeypatch, *valores):
    """Contesta las ventanas de sí/no en orden y guarda las preguntas."""
    preguntas, pendientes = [], list(valores)

    def confirmar(self, pregunta, si="&Sí", si_por_defecto=False):
        preguntas.append(pregunta)
        return pendientes.pop(0) if pendientes else False
    monkeypatch.setattr(base.Pantalla, "confirmar", confirmar)
    return preguntas


def _avisos(monkeypatch):
    textos = []
    monkeypatch.setattr(base.Pantalla, "mostrar_aviso", lambda self, t: textos.append(t))
    return textos


# --- Respaldos -------------------------------------------------------------------------
def test_menu_abre_respaldos_y_ctrl_b_respalda(visible, qapp):
    v = visible
    v.acciones["Respaldar ahora"].trigger()
    p = v.pantalla_visible()
    assert isinstance(p, PantallaRespaldos)
    assert p.txt_destino.hasFocus()
    QTest.keyClicks(p.txt_destino, str(v.tmp / "usb"))
    QTest.keyClick(p.txt_destino, Qt.Key_B, Qt.ControlModifier)  # mismo atajo, ya en la pantalla
    assert len(list((v.tmp / "usb").glob("*.ci-respaldo"))) == 1
    assert p.tabla.rowCount() == 1 and p.tabla.item(0, 1).text() == "Manual"
    assert not v.lbl_aviso_respaldo.isVisibleTo(v)  # ya hay respaldo fuera del equipo
    assert "nunca" not in v.lbl_respaldo.text()
    # Con la pantalla ya abierta, el atajo del menú respalda de una vez.
    v.acciones["Respaldar ahora"].trigger()
    assert len(list((v.tmp / "usb").glob("*.ci-respaldo"))) == 2


def test_barra_de_estado_avisa_sin_respaldo_externo(ventana):
    assert ventana.lbl_aviso_respaldo.isVisibleTo(ventana)
    assert "fuera del equipo" in ventana.lbl_aviso_respaldo.text()


def test_respaldar_con_contrasenas_distintas(ventana):
    p = ventana.abrir_desde_menu("Respaldar ahora")
    p.txt_destino.setText(str(ventana.tmp))
    p.txt_contrasena.setText("uno")
    p.txt_confirmar.setText("dos")
    assert p.respaldar_ahora() is None
    assert p.lbl_error.text() == MSG_NO_COINCIDE
    p.txt_destino.clear()
    assert p.respaldar_ahora() is None and "Elija la carpeta" in p.lbl_error.text()


def test_restaurar_el_seleccionado(visible, monkeypatch):
    v = visible
    p = v.abrir_desde_menu("Respaldar ahora")
    p.txt_destino.setText(str(v.tmp / "usb"))
    p.respaldar_ahora()
    cortes.eliminar(v.con, v.b["ids"]["d1"])
    p.tabla.selectRow(0)
    resultados = []
    monkeypatch.setattr(PantallaRespaldos, "mostrar_resultado", lambda self, t: resultados.append(t))

    preguntas = _respuestas(monkeypatch, False)
    assert not p.restaurar_seleccionado()  # dijo que no
    assert cortes.obtener(v.con, v.b["ids"]["d1"]) is None

    _respuestas(monkeypatch, True)
    QTest.keyClick(p.tabla, Qt.Key_R, Qt.ControlModifier | Qt.ShiftModifier)
    assert cortes.obtener(v.con, v.b["ids"]["d1"]) is not None
    assert "Toda la información actual se reemplazará" in preguntas[0]
    assert "quedó guardada en" in resultados[0]
    tipos = [p.tabla.item(i, 1).text() for i in range(p.tabla.rowCount())]
    assert "Previo" in tipos


def test_restaurar_cifrado_pide_contrasena(ventana, monkeypatch):
    v = ventana
    ruta = respaldos.crear(v.con, v.tmp, "MANUAL", contrasena="clave")
    p = v.abrir_desde_menu("Restaurar respaldo")
    _respuestas(monkeypatch, True, True)
    monkeypatch.setattr(PantallaRespaldos, "mostrar_resultado", lambda self, t: None)
    monkeypatch.setattr(PantallaRespaldos, "pedir_contrasena", lambda self, r: None)
    assert not p.restaurar(ruta)  # canceló la contraseña
    monkeypatch.setattr(PantallaRespaldos, "pedir_contrasena", lambda self, r: "clave")
    assert p.restaurar(ruta)


def test_restaurar_archivo_invalido(ventana, monkeypatch):
    avisos = _avisos(monkeypatch)
    malo = ventana.tmp / "malo.ci-respaldo"
    malo.write_bytes(b"x")
    p = ventana.abrir_desde_menu("Restaurar respaldo")
    assert not p.restaurar(malo)
    assert avisos == [respaldos.MSG_INVALIDO]


def test_al_cerrar_hace_respaldo_automatico(qapp, con, tmp_path):
    configuracion.escribir(con, "carpeta_respaldos", str(tmp_path))
    v = VentanaPrincipal(con)
    v.close()
    v2 = VentanaPrincipal(con)
    v2.close()  # mismo día: no repite
    assert [f["tipo"] for f in respaldos.listar(con)] == ["AUTOMATICO"]


# --- Contraseña / palabra de confirmación ------------------------------------------------
def test_dialogo_de_confirmacion_no_cierra_si_no_coincide(qapp):
    d = DialogoContrasena("Cierre", "Escriba CERRAR", lambda t: "" if t == "CERRAR" else "No.", ocultar=False)
    QTest.keyClicks(d.campo, "cerrar mal")
    QTest.keyClick(d.campo, Qt.Key_Return)
    assert d.result() == 0 and d.lbl_error.text() == "No."
    d.campo.clear()
    QTest.keyClicks(d.campo, "CERRAR")
    QTest.keyClick(d.campo, Qt.Key_Return)
    assert d.result() == 1


# --- Cierre de ejercicio -------------------------------------------------------------------
def test_cierre_desde_el_menu(visible, monkeypatch):
    v = visible
    p = v.abrir_desde_menu("Cerrar ejercicio")
    assert isinstance(p, PantallaCierre)
    assert (p.anio, p.mes) == (ANTERIOR.year, ANTERIOR.month)  # propone el mes pasado
    assert p.btn_cerrar.isEnabled()
    assert p.tabla_previa.rowCount() == 3  # dos sucursales y el total
    assert p.lbl_faltantes.isVisibleTo(p)  # hay un faltante por atender en el periodo

    preguntas = _respuestas(monkeypatch, True)
    confirmaciones = []
    monkeypatch.setattr(PantallaCierre, "pedir_confirmacion_final",
                        lambda self: confirmaciones.append(1) or False)
    assert p.cerrar() is None  # canceló la contraseña
    assert cierres.ultimo_cierre(v.con) is None
    assert "Antes se hará un respaldo automático" in preguntas[0]

    _respuestas(monkeypatch, True)
    monkeypatch.setattr(PantallaCierre, "pedir_confirmacion_final", lambda self: True)
    resultado = []
    monkeypatch.setattr(PantallaCierre, "mostrar_resultado", lambda self, t: resultado.append(t))
    QTest.keyClick(p.cmb_mes, Qt.Key_Return, Qt.ControlModifier)
    assert cierres.ultimo_cierre(v.con) == FIN_ANTERIOR
    assert "Respaldo previo" in resultado[0]
    assert p.tabla_cierres.rowCount() == 1
    assert not p.btn_cerrar.isEnabled() and "ya está cerrado" in p.lbl_error.text()
    assert "Se puede capturar desde el" in p.lbl_estado.text()
    assert any(f["tipo"] == "PREVIO" for f in respaldos.listar(v.con))


def test_mes_sin_datos_y_alt_flechas(visible):
    p = visible.abrir_desde_menu("Cerrar ejercicio")
    p.poner_periodo(2020, 1)
    assert not p.btn_cerrar.isEnabled()
    assert p.lbl_error.text() == cierres.MSG_SIN_DATOS
    QTest.keyClick(p.cmb_mes, Qt.Key_Right, Qt.AltModifier)
    assert (p.anio, p.mes) == (2020, 2)
    QTest.keyClick(p.cmb_mes, Qt.Key_Left, Qt.AltModifier)
    QTest.keyClick(p.cmb_mes, Qt.Key_Left, Qt.AltModifier)
    assert (p.anio, p.mes) == (2019, 12)


def test_cierre_pide_la_contrasena_del_contador(con_contrasena, ventana, monkeypatch):
    p = ventana.abrir_desde_menu("Cerrar ejercicio")
    avisos = []
    monkeypatch.setattr(PantallaCierre, "mostrar_aviso", lambda self, t: avisos.append(t))
    assert not p.pedir_confirmacion_final()  # sin contraseña no se puede cerrar
    assert avisos == [MSG_SIN_CONTRASENA]

    acceso.crear_contador(ventana.con, "Ana", "secreta123")
    vistos = []

    def exec_(dialogo):
        vistos.append(dialogo)
        dialogo.campo.setText("CERRAR")  # ya no basta la palabra
        dialogo.accept()
        assert dialogo.lbl_error.text() == MSG_CONTRASENA
        dialogo.campo.setText("secreta123")
        dialogo.accept()
        return dialogo.result()
    monkeypatch.setattr(DialogoContrasena, "exec", exec_)
    assert p.pedir_confirmacion_final()
    assert vistos[0].campo.echoMode() == vistos[0].campo.EchoMode.Password


def test_registro_diario_bloquea_lo_cerrado(ventana, monkeypatch, tmp_path):
    v = ventana
    cierres.cerrar(v.con, ANTERIOR.year, ANTERIOR.month,
                   lambda: respaldos.crear(v.con, tmp_path, "PREVIO"))
    v.refrescar()
    for i in range(v.barra_lateral.count()):
        if v.barra_lateral.item(i).data(Qt.UserRole) == v.b["s1"]:
            v.barra_lateral.setCurrentRow(i)
    registro = next(p for p in v.pantallas if isinstance(p, RegistroDiario))
    registro.editar(v.b["ids"]["n1"])  # corte del último día del mes cerrado
    assert "ejercicio cerrado" in registro.lbl_error.text()
    assert not registro.btn_eliminar.isVisibleTo(registro)
    registro.nuevo()
    minimo = QDate(FIN_ANTERIOR).addDays(1)
    assert registro.fecha.minimumDate() == min(minimo, QDate.currentDate())


# --- Configuración ---------------------------------------------------------------------------
def test_configuracion_valida_guarda_y_descarta(visible):
    v = visible
    v.acciones["Parámetros del sistema"].trigger()
    p = v.pantalla_visible()
    assert isinstance(p, PantallaConfiguracion)
    p.txt_umbral.setText("-5")
    assert not p.guardar()
    assert p.lbl_error.text() == "El valor ingresado para el umbral de tolerancia no es válido."

    p.txt_umbral.setText("2.50")
    p.spn_conservar.setValue(10)
    p.cmb_frecuencia.setCurrentIndex(p.cmb_frecuencia.findData("SEMANAL"))
    QTest.keyClick(p.spn_conservar, Qt.Key_S, Qt.ControlModifier)
    assert cortes.umbral(v.con) == 250
    assert configuracion.leer(v.con, "respaldos_a_conservar") == "10"
    assert configuracion.leer(v.con, "frecuencia_respaldo") == "SEMANAL"

    p.spn_conservar.setValue(99)
    QTest.keyClick(p.spn_conservar, Qt.Key_Escape)
    assert p.spn_conservar.value() == 10


def test_respaldos_lleva_a_configuracion(ventana):
    p = ventana.abrir_desde_menu("Respaldar ahora")
    p.btn_config.click()
    assert isinstance(ventana.pantalla_visible(), PantallaConfiguracion)
