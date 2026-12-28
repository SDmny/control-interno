"""Pantallas del bloque G: acceso (RF-01), perfil (RF-02), asistente (RF-03) y bloqueo por
inactividad, manejadas como lo haría el contador, sobre todo con el teclado."""
from datetime import date

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest

from control_interno import app as arranque
from control_interno.repos import cajeros, configuracion, empresa, sucursales
from control_interno.servicios import acceso, contrasenas, primer_uso
from control_interno.ui.acceso import DialogoAcceso
from control_interno.ui.asistente import MSG_GUARDE_CLAVE, AsistenteInicial
from control_interno.ui.modulos.perfil import MSG_CONTRASENA_CAMBIADA, PantallaPerfil
from control_interno.ui.ventana_principal import VentanaPrincipal
from control_interno.ui.widgets.clave_recuperacion import DialogoClave
from control_interno.ui.widgets.inactividad import VigilanteInactividad

pytestmark = pytest.mark.usefixtures("con_contrasena")


@pytest.fixture
def listo(con):
    """Programa ya configurado, con contraseña secreta123."""
    empresa.guardar(con, "Farmacia del Centro")
    sucursales.crear(con, "CD", clave="100")
    clave = acceso.crear_contador(con, "Ana Contadora", "secreta123")
    primer_uso.terminar(con)
    configuracion.escribir(con, "clave_prueba", clave)
    return con


def _mostrar(ventana):
    ventana.show()
    ventana.activateWindow()
    QTest.qWaitForWindowActive(ventana)


def _alt(boton, letra: str) -> None:
    """Alt+letra de un botón (letra subrayada). Sin ventana real Qt no entrega los mnemónicos,
    así que se comprueba la tecla y se pulsa el botón."""
    assert boton.shortcut() == QKeySequence(f"Alt+{letra}"), boton.text()
    boton.click()


def _escribir(campo, texto):
    campo.clear()
    if texto.isascii():
        QTest.keyClicks(campo, texto)
    else:  # QTest solo teclea ASCII
        campo.insert(texto)


# --- RF-01: pantalla de acceso ------------------------------------------------------------
def test_acceso_con_enter(qapp, listo):
    d = DialogoAcceso(listo)
    assert "Farmacia del Centro" in d.lbl_empresa.text()
    _escribir(d.txt_contrasena, "mala")
    QTest.keyClick(d.txt_contrasena, Qt.Key_Return)
    assert d.result() == 0 and d.lbl_error.text() == acceso.MSG_INCORRECTA
    _escribir(d.txt_contrasena, "secreta123")
    QTest.keyClick(d.txt_contrasena, Qt.Key_Return)
    assert d.result() == 1


def test_cinco_fallos_bloquean(qapp, listo):
    d = DialogoAcceso(listo)
    for _ in range(5):
        _escribir(d.txt_contrasena, "mala")
        d.entrar()
    assert not d.txt_contrasena.isEnabled() and not d.btn_entrar.isEnabled()
    assert "Espere" in d.lbl_error.text()
    assert d._reloj.isActive()
    # Cerrar y reabrir no quita el bloqueo.
    d2 = DialogoAcceso(listo)
    assert not d2.txt_contrasena.isEnabled()
    configuracion.escribir(listo, "acceso_bloqueado_hasta", "")  # pasó el minuto
    d2._actualizar_bloqueo()
    assert d2.txt_contrasena.isEnabled() and d2.lbl_error.text() == ""
    d.salir()
    d2.salir()


def test_olvido_contrasena_con_teclado(qapp, listo, monkeypatch):
    d = DialogoAcceso(listo)
    _mostrar(d)
    _alt(d.btn_olvido, "O")
    assert d.paginas.currentIndex() == 1
    QTest.keyClick(d.txt_clave, Qt.Key_Escape)  # Esc regresa al acceso, no cierra
    assert d.paginas.currentIndex() == 0 and d.isVisible()
    d.mostrar_restablecer()
    claves = []
    monkeypatch.setattr(DialogoAcceso, "mostrar_clave_nueva", lambda self, c: claves.append(c))
    _escribir(d.txt_clave, configuracion.leer(listo, "clave_prueba").lower())
    QTest.keyClick(d.txt_clave, Qt.Key_Return)
    assert d.txt_nueva.hasFocus()
    _escribir(d.txt_nueva, "nueva1234")
    QTest.keyClick(d.txt_nueva, Qt.Key_Return)
    _escribir(d.txt_confirmar, "nueva1234")
    QTest.keyClick(d.txt_confirmar, Qt.Key_Return)
    assert d.result() == 1 and len(claves) == 1
    assert contrasenas.verificar_contador(listo, "nueva1234")
    d.close()


def test_restablecer_con_clave_mala(qapp, listo):
    d = DialogoAcceso(listo)
    d.mostrar_restablecer()
    _escribir(d.txt_clave, "AAAAA-AAAAA-AAAAA-AAAAA")
    _escribir(d.txt_nueva, "nueva1234")
    _escribir(d.txt_confirmar, "nueva1234")
    assert d.restablecer() is None
    assert d.lbl_error_rest.text() == acceso.MSG_CLAVE


def test_en_modo_bloqueo_esc_no_cierra(qapp, listo):
    d = DialogoAcceso(listo, bloqueo=True)
    d.show()
    QTest.keyClick(d.txt_contrasena, Qt.Key_Escape)
    assert d.isVisible()
    assert "Desbloquear" in d.btn_entrar.text()
    d.salir()
    assert not d.isVisible() and d.result() == 0


def test_dialogo_clave_exige_confirmar(qapp):
    d = DialogoClave("ABCDE-FGHJK-MNPQR-STUVW")
    d.show()
    assert not d.btn_continuar.isEnabled()
    QTest.keyClick(d, Qt.Key_Escape)
    assert d.isVisible()  # no se puede saltar sin confirmar
    QTest.keyClick(d.panel.chk_guardada, Qt.Key_Space)
    assert d.btn_continuar.isEnabled()
    d.panel.copiar()
    from PySide6.QtGui import QGuiApplication
    assert QGuiApplication.clipboard().text() == "ABCDE-FGHJK-MNPQR-STUVW"
    d.close()


def test_guardar_clave_en_archivo(qapp, tmp_path, monkeypatch):
    d = DialogoClave("ABCDE-FGHJK-MNPQR-STUVW")
    ruta = tmp_path / "clave.txt"
    monkeypatch.setattr(type(d.panel), "pedir_ruta", lambda self: str(ruta))
    assert d.panel.guardar_archivo()
    assert "ABCDE-FGHJK-MNPQR-STUVW" in ruta.read_text(encoding="utf-8")


# --- RF-03: asistente ------------------------------------------------------------------------
def test_asistente_completo_con_teclado(qapp, con, tmp_path):
    a = AsistenteInicial(con)
    _mostrar(a)
    assert a.paso == 1 and not a.btn_anterior.isEnabled()
    # Paso 1: Enter pasa de campo en campo; en el último, sigue.
    _escribir(a.txt_nombre, "Ana Contadora")
    for _ in range(3):
        QTest.keyClick(a.focusWidget(), Qt.Key_Return)
    assert a.txt_contrasena.hasFocus()
    _escribir(a.txt_contrasena, "corta")
    QTest.keyClick(a.txt_contrasena, Qt.Key_Return)
    _escribir(a.txt_confirmar, "corta")
    QTest.keyClick(a.txt_confirmar, Qt.Key_Return)
    assert "al menos 8 caracteres" in a.lbl_error.text()
    _escribir(a.txt_contrasena, "secreta123")
    _escribir(a.txt_confirmar, "secreta123")
    QTest.keyClick(a.txt_confirmar, Qt.Key_Return)
    assert a.paso == 1 and a.pasos_contrasena.currentIndex() == 1  # muestra la clave
    clave = a.panel_clave.clave
    assert len(clave) == 23
    assert not a.siguiente() and a.lbl_error.text() == MSG_GUARDE_CLAVE
    a.panel_clave.chk_guardada.setChecked(True)
    QTest.keyClick(a, Qt.Key_Return, Qt.ControlModifier)
    assert a.paso == 2
    # Paso 2: nombre de empresa obligatorio.
    assert not a.siguiente()
    _escribir(a.form_empresa.txt_nombre, "Farmacia del Centro")
    _alt(a.btn_siguiente, "S")
    assert a.paso == 3 and empresa.obtener(con)["nombre"] == "Farmacia del Centro"
    # Paso 3: al menos una sucursal; Enter en la clave la agrega.
    assert not a.siguiente() and a.lbl_error.text() == primer_uso.MSG_SIN_SUCURSAL
    _escribir(a.txt_sucursal, "CD")
    QTest.keyClick(a.txt_sucursal, Qt.Key_Return)
    _escribir(a.txt_clave_suc, "100")
    QTest.keyClick(a.txt_clave_suc, Qt.Key_Return)
    _escribir(a.txt_sucursal, "cd")
    assert not a.agregar_sucursal() and a.lbl_error.text() == sucursales.MSG_DUPLICADA
    _escribir(a.txt_sucursal, "Suc 1")
    QTest.keyClick(a.txt_sucursal, Qt.Key_Return)
    QTest.keyClick(a.txt_clave_suc, Qt.Key_Return)
    _escribir(a.txt_sucursal, "Suc 9")
    a.agregar_sucursal()
    a.lst_sucursales.setFocus()
    a.lst_sucursales.setCurrentRow(2)
    QTest.keyClick(a.lst_sucursales, Qt.Key_Delete)
    assert a.nuevas_sucursales() == [("CD", "100"), ("Suc 1", None)]
    QTest.keyClick(a.txt_turnos, Qt.Key_Return)
    assert a.paso == 4
    assert [s["nombre"] for s in sucursales.listar(con)] == ["CD", "Suc 1"]
    # Paso 4: carpeta sin permiso de escritura.
    archivo = tmp_path / "archivo"
    archivo.write_text("x")
    _escribir(a.txt_carpeta, str(archivo / "sub"))
    QTest.keyClick(a.txt_carpeta, Qt.Key_Return)
    assert a.lbl_error.text() == "No se puede escribir en la carpeta seleccionada. Elija otra."
    _escribir(a.txt_carpeta, str(tmp_path / "respaldos"))
    QTest.keyClick(a.txt_carpeta, Qt.Key_Return)
    assert a.paso == 5 and "Terminar" in a.btn_siguiente.text()
    # Alt+A regresa sin perder nada.
    _alt(a.btn_anterior, "A")
    assert a.paso == 4 and a.txt_carpeta.text() == str(tmp_path / "respaldos")
    a.siguiente()
    QTest.keyClick(a.chk_migrar, Qt.Key_Space)
    assert a.siguiente()
    assert a.result() == 1 and a.abrir_migracion
    assert not primer_uso.requiere_asistente(con)
    assert acceso.iniciar_sesion(con, "secreta123").correcto


def test_asistente_continua_donde_se_quedo(qapp, con, monkeypatch):
    a = AsistenteInicial(con)
    _escribir(a.txt_nombre, "Ana")
    _escribir(a.txt_contrasena, "secreta123")
    _escribir(a.txt_confirmar, "secreta123")
    a.siguiente()
    a.panel_clave.chk_guardada.setChecked(True)
    a.siguiente()
    _escribir(a.form_empresa.txt_nombre, "Farmacia")
    a.siguiente()
    assert a.paso == 3
    monkeypatch.setattr(AsistenteInicial, "confirmar_salida", lambda self: True)
    a.reject()  # Esc: sale
    assert a.result() == 0
    b = AsistenteInicial(con)
    assert b.paso == 3
    b.anterior()
    b.anterior()
    assert b.paso == 1 and b.pasos_contrasena.currentIndex() == 2  # ya creada


def test_esc_con_la_clave_en_pantalla_no_sale(qapp, con, monkeypatch):
    a = AsistenteInicial(con)
    _escribir(a.txt_nombre, "Ana")
    _escribir(a.txt_contrasena, "secreta123")
    _escribir(a.txt_confirmar, "secreta123")
    a.siguiente()
    preguntas = []
    monkeypatch.setattr(AsistenteInicial, "confirmar_salida", lambda self: preguntas.append(1) or True)
    a.reject()
    assert preguntas == [] and a.lbl_error.text() == MSG_GUARDE_CLAVE


def test_asistente_con_datos_anteriores(qapp, con):
    """Una base de antes del bloque G (con empresa y sucursales, sin contraseña)."""
    empresa.guardar(con, "Farmacia")
    sucursales.crear(con, "CD")
    a = AsistenteInicial(con)
    assert a.paso == 1
    _escribir(a.txt_nombre, "Ana")
    _escribir(a.txt_contrasena, "secreta123")
    _escribir(a.txt_confirmar, "secreta123")
    a.siguiente()
    a.panel_clave.chk_guardada.setChecked(True)
    a.siguiente()
    assert a.form_empresa.txt_nombre.text() == "Farmacia"
    a.siguiente()
    assert "ya registrada" in a.lst_sucursales.item(0).text()
    assert a.siguiente() and a.paso == 4


def test_arranque_elige_asistente_o_acceso(qapp, con, monkeypatch):
    vistos = []
    monkeypatch.setattr(AsistenteInicial, "exec", lambda self: vistos.append("asistente") or 0)
    monkeypatch.setattr(DialogoAcceso, "exec", lambda self: vistos.append("acceso") or 1)
    assert arranque.iniciar_sesion(con) == (False, False)
    acceso.crear_contador(con, "Ana", "secreta123")
    primer_uso.terminar(con)
    assert arranque.iniciar_sesion(con) == (True, False)
    assert vistos == ["asistente", "acceso"]


def test_demo_no_pide_asistente(con):
    arranque._datos_demo(con)
    assert not primer_uso.requiere_asistente(con)
    assert acceso.iniciar_sesion(con, arranque.CONTRASENA_DEMO).correcto
    assert cajeros.listar(con)


# --- RF-02: perfil -----------------------------------------------------------------------------
@pytest.fixture
def ventana(qapp, listo):
    v = VentanaPrincipal(listo, vigilar_inactividad=False)
    _mostrar(v)
    yield v
    v.close()


def test_perfil_desde_el_menu(ventana):
    p = ventana.abrir_desde_menu("Perfil del contador")
    assert isinstance(p, PantallaPerfil)
    assert p.txt_nombre.text() == "Ana Contadora"
    _escribir(p.txt_nombre, "")
    assert not p.guardar_datos() and p.lbl_error_datos.text() == acceso.MSG_NOMBRE
    _escribir(p.txt_nombre, "Ana María")
    _escribir(p.txt_correo, "ana@ejemplo.mx")
    p.txt_correo.setFocus()
    QTest.keyClick(p.txt_correo, Qt.Key_S, Qt.ControlModifier)
    assert acceso.contador(ventana.con)["correo"] == "ana@ejemplo.mx"
    assert acceso.nombre_contador(ventana.con) == "Ana María"


def test_perfil_cambiar_contrasena_con_teclado(ventana):
    p = ventana.abrir_desde_menu("Perfil del contador")
    avisos = []
    p.aviso.connect(avisos.append)
    p.txt_actual.setFocus()
    _escribir(p.txt_actual, "mala")
    QTest.keyClick(p.txt_actual, Qt.Key_Return)
    _escribir(p.txt_nueva, "nueva1234")
    QTest.keyClick(p.txt_nueva, Qt.Key_Return)
    _escribir(p.txt_confirmar, "nueva1234")
    QTest.keyClick(p.txt_confirmar, Qt.Key_Return)
    assert p.lbl_error_contrasena.text() == "La contraseña actual no es correcta."
    _escribir(p.txt_actual, "secreta123")
    p.txt_actual.setFocus()
    QTest.keyClick(p.txt_actual, Qt.Key_S, Qt.ControlModifier)  # Ctrl+S en esta tarjeta
    assert avisos == [MSG_CONTRASENA_CAMBIADA]
    assert contrasenas.verificar_contador(ventana.con, "nueva1234")
    assert p.txt_actual.text() == ""


def test_perfil_nueva_clave(ventana, monkeypatch):
    p = ventana.abrir_desde_menu("Perfil del contador")
    monkeypatch.setattr(PantallaPerfil, "pedir_actual", lambda self: None)
    assert p.generar_clave() is None
    mostradas = []
    monkeypatch.setattr(PantallaPerfil, "pedir_actual", lambda self: "secreta123")
    monkeypatch.setattr(PantallaPerfil, "mostrar_clave", lambda self, c: mostradas.append(c))
    p.txt_nombre.setFocus()
    QTest.keyClick(p.txt_nombre, Qt.Key_K, Qt.ControlModifier | Qt.ShiftModifier)
    assert len(mostradas) == 1
    acceso.restablecer(ventana.con, mostradas[0], "nueva1234", "nueva1234")


# --- Bloqueo por inactividad (ERS 3.3.2) -----------------------------------------------------
def test_vigilante_avisa_tras_los_minutos_configurados(qapp, listo):
    ahora = [0.0]
    v = VigilanteInactividad(listo, reloj=lambda: ahora[0])
    avisos = []
    v.inactivo.connect(lambda: avisos.append(1))
    configuracion.escribir(listo, "minutos_inactividad", "2")
    ahora[0] = 119
    assert not v.revisar()
    ahora[0] = 120
    assert v.revisar() and avisos == [1]
    v.reiniciar()
    assert not v.revisar()
    v.pausado = True
    ahora[0] = 10_000
    assert not v.revisar()


def test_ventana_se_bloquea_y_desbloquea(ventana, monkeypatch):
    respuestas = [True]
    pedidas = []

    def pedir(self):
        pedidas.append(self.centralWidget().isVisible())
        return respuestas.pop(0)
    monkeypatch.setattr(VentanaPrincipal, "pedir_contrasena_bloqueo", pedir)
    QTest.keyClick(ventana, Qt.Key_L, Qt.ControlModifier)
    assert pedidas == [False]  # el contenido no se ve mientras pide la contraseña
    assert ventana.centralWidget().isVisible() and ventana.menuBar().isEnabled()
    respuestas.append(False)  # eligió "Salir del programa"
    ventana.vigilante.inactivo.emit()
    assert not ventana.isVisible()
