"""Pantalla Registro diario (RF-10 a RF-14, RF-19) manejada como lo haría el contador."""
from datetime import date, timedelta

import pytest
from PySide6.QtCore import QDate

from control_interno.repos import cajeros, cortes, empresa, sucursales, turnos
from control_interno.ui.modulos.registro_diario import COL_FALTANTE
from control_interno.ui.ventana_principal import VentanaPrincipal

HOY = date.today()


@pytest.fixture
def ventana(qapp, con):
    empresa.guardar(con, "Farmacia")
    s = sucursales.crear(con, "Suc 1")
    turnos.crear(con, s, "Matutino")
    turnos.crear(con, s, "Vespertino")
    cajeros.crear(con, "Ana López", s)
    v = VentanaPrincipal(con)
    v.id_sucursal = s
    yield v
    v.close()


def _elegir_sucursal(v, id_sucursal):
    for i in range(v.barra_lateral.count()):
        if v.barra_lateral.item(i).data(256) == id_sucursal:  # Qt.UserRole
            v.barra_lateral.setCurrentRow(i)


@pytest.fixture
def pantalla(ventana):
    _elegir_sucursal(ventana, ventana.id_sucursal)
    p = ventana.pestanas.widget(0)
    assert p.titulo == "Registro diario"
    return p


def _capturar(p, ventas="8678.50", efectivo="8274", salidas="420", concepto="Garrafones",
              cajero="Ana López", **otros):
    p.cajero.setEditText(cajero)
    p.txt_ventas.setText(ventas)
    p.txt_efectivo.setText(efectivo)
    p.txt_salidas.setText(salidas)
    p.txt_concepto.setText(concepto)
    for campo, valor in otros.items():
        getattr(p, f"txt_{campo}").setText(valor)


def test_sin_sucursal_pide_elegir_una(ventana):
    _elegir_sucursal(ventana, None)
    p = ventana.pestanas.widget(0)
    assert p.marco_nota.isVisibleTo(p)
    assert not p.contenido.isVisibleTo(p)


def test_formulario_inicia_hoy_con_turnos_de_la_sucursal(pantalla):
    p = pantalla
    assert p.fecha.date().toPython() == HOY
    assert [p.cmb_turno.itemText(i) for i in range(p.cmb_turno.count())] == ["Matutino", "Vespertino"]
    assert p.fecha.maximumDate().toPython() == HOY  # no deja elegir fechas futuras


def test_diferencia_en_vivo_con_color(pantalla):
    p = pantalla
    _capturar(p, ventas="1000", efectivo="1000", salidas="", concepto="")
    assert p.lbl_diferencia.text() == "$ 0.00"
    assert p.lbl_diferencia.property("estado") == "cuadra"
    p.txt_efectivo.setText("990")
    assert p.lbl_diferencia.text() == "-$ 10.00"
    assert p.lbl_diferencia.property("estado") == "faltante"
    p.txt_tarjeta.setText("25")
    assert p.lbl_diferencia.property("estado") == "sobrante"
    assert p.lbl_recibido.text() == "Recibido: $ 1,015.00"


def test_importe_invalido_se_marca_al_escribir(pantalla):
    p = pantalla
    p.txt_efectivo.setText("abc")
    assert p.txt_efectivo.property("invalido") is True
    assert p.lbl_error.text() == "Ingrese un importe válido igual o mayor a cero."
    p.txt_efectivo.setText("-5")
    assert p.txt_efectivo.property("invalido") is True
    p.txt_efectivo.setText("5")
    assert p.txt_efectivo.property("invalido") is False
    assert not p.lbl_error.isVisibleTo(p)
    p.txt_salidas.setText("-5")  # las salidas sí aceptan negativos (ajustes del Excel)
    assert p.txt_salidas.property("invalido") is False


def test_guardar_corte_crea_faltante_y_pasa_al_siguiente_turno(pantalla, con):
    p = pantalla
    _capturar(p)
    p.btn_guardar.click()
    assert not p.lbl_error.isVisibleTo(p), p.lbl_error.text()
    r = con.execute("SELECT * FROM registro_diario").fetchone()
    assert r["diferencia_corte"] == 1550 and r["concepto_salida"] == "Garrafones"
    assert con.execute("SELECT importe FROM faltantes_caja").fetchone()[0] == 1550
    assert p.tabla.rowCount() == 1
    assert p.tabla.item(0, COL_FALTANTE).text() == "Por atender"
    # queda listo para el vespertino del mismo día
    assert p.id_actual is None
    assert p.cmb_turno.currentText() == "Vespertino"
    assert p.txt_ventas.text() == ""


def test_mensajes_de_la_ers(pantalla):
    p = pantalla
    _capturar(p, concepto="")
    p.btn_guardar.click()
    assert p.lbl_error.text() == "Especifique el motivo de la salida adicional."
    _capturar(p, cajero="")
    p.btn_guardar.click()
    assert p.lbl_error.text() == "Debe seleccionar al cajero responsable del turno."


def test_cajero_nuevo_se_registra_solo_si_el_corte_se_guarda(pantalla, con):
    p = pantalla
    _capturar(p, cajero="Beto Ruiz", concepto="")  # falta concepto
    p.btn_guardar.click()
    assert cajeros.id_por_nombre(con, "Beto Ruiz") is None
    _capturar(p, cajero="Beto Ruiz")
    p.btn_guardar.click()
    id_beto = cajeros.id_por_nombre(con, "Beto Ruiz")
    assert id_beto is not None
    assert cajeros.obtener(con, id_beto)["id_sucursal_preferida"] == p.contexto


def test_duplicado_avisa_y_abre_para_editar(pantalla, con):
    p = pantalla
    _capturar(p)
    p.btn_guardar.click()
    id_reg = con.execute("SELECT id_registro FROM registro_diario").fetchone()[0]
    p.cmb_turno.setCurrentIndex(0)  # vuelve a Matutino, mismo día
    assert p.aviso_duplicado.isVisibleTo(p)
    # si aun así guarda, pregunta si lo abre
    preguntas = []
    p.confirmar = lambda texto, **_: preguntas.append(texto) or True
    _capturar(p, ventas="1")
    p.btn_guardar.click()
    assert preguntas == [cortes.MSG_DUPLICADO]
    assert p.id_actual == id_reg
    assert p.txt_ventas.text() == "8,678.50"   # se cargó el guardado, no lo escrito
    assert p.fecha.isEnabled() and p.cmb_turno.isEnabled()


def test_editar_desde_la_lista_y_quitar_faltante(pantalla, con):
    p = pantalla
    _capturar(p)
    p.btn_guardar.click()
    p.tabla.selectRow(0)
    assert p.lbl_form.text() == "Editar corte"
    p.txt_efectivo.setText("8258.50")  # ahora cuadra
    assert p.lbl_diferencia.property("estado") == "cuadra"
    p.btn_guardar.click()
    assert con.execute("SELECT COUNT(*) FROM faltantes_caja").fetchone()[0] == 0
    assert con.execute("SELECT COUNT(*) FROM registro_diario").fetchone()[0] == 1
    assert p.tabla.item(0, COL_FALTANTE).text() == ""


def test_lista_por_mes(pantalla, con):
    p = pantalla
    inicio_mes = HOY.replace(day=1)
    mes_pasado = inicio_mes - timedelta(days=1)
    p.fecha.setDate(QDate(mes_pasado))
    _capturar(p)
    p.btn_guardar.click()
    assert p.mes == (mes_pasado.year, mes_pasado.month)  # la lista sigue al corte guardado
    assert p.tabla.rowCount() == 1
    p.mover_mes(1)
    assert p.tabla.rowCount() == 0
    assert not p.btn_mes_sig.isEnabled()  # no hay meses futuros


def test_corte_archivado_es_solo_lectura(pantalla, con):
    p = pantalla
    _capturar(p)
    p.btn_guardar.click()
    con.execute("UPDATE registro_diario SET archivado = 1")
    p.recargar()
    p.tabla.selectRow(0)
    assert not p.btn_guardar.isEnabled()
    assert p.lbl_error.text() == cortes.MSG_CERRADO


# --- cambiar fecha o turno de un corte guardado -----------------------------
def _guardar_y_abrir(p, con):
    _capturar(p)
    p.btn_guardar.click()
    p.tabla.selectRow(0)
    return con.execute("SELECT id_registro FROM registro_diario").fetchone()[0]


def test_cambiar_turno_pide_confirmacion(pantalla, con):
    p = pantalla
    id_reg = _guardar_y_abrir(p, con)
    preguntas = []
    p.confirmar = lambda texto, **kw: preguntas.append((texto, kw)) or True
    p.cmb_turno.setCurrentIndex(1)  # Vespertino
    p.btn_guardar.click()
    texto, kw = preguntas[0]
    assert "Matutino" in texto and "Vespertino" in texto
    assert kw["si_por_defecto"] is True
    r = cortes.obtener(con, id_reg)
    assert r["turno"] == "Vespertino"
    assert con.execute("SELECT COUNT(*) FROM registro_diario").fetchone()[0] == 1


def test_si_no_confirma_no_se_mueve(pantalla, con):
    p = pantalla
    id_reg = _guardar_y_abrir(p, con)
    p.confirmar = lambda texto, **kw: False
    p.fecha.setDate(p.fecha.date().addDays(-1))
    p.btn_guardar.click()
    assert cortes.obtener(con, id_reg)["fecha"] == HOY.isoformat()
    assert p.id_actual == id_reg  # sigue abierto con lo escrito


def test_sin_cambio_de_fecha_ni_turno_no_pregunta(pantalla, con):
    p = pantalla
    _guardar_y_abrir(p, con)
    p.confirmar = lambda *a, **kw: pytest.fail("no debía preguntar")
    p.txt_efectivo.setText("8000")
    p.btn_guardar.click()
    assert not p.lbl_error.isVisibleTo(p)


def test_mover_a_turno_ocupado_avisa_sin_preguntar(pantalla, con):
    p = pantalla
    _capturar(p)
    p.btn_guardar.click()               # Matutino
    _capturar(p)
    p.btn_guardar.click()               # Vespertino
    p.tabla.selectRow(0)
    otro = 1 - p.cmb_turno.currentIndex()
    p.cmb_turno.setCurrentIndex(otro)
    assert p.aviso_duplicado.isVisibleTo(p)
    assert not p.btn_abrir_existente.isVisibleTo(p)
    p.confirmar = lambda *a, **kw: pytest.fail("no debía preguntar")
    p.btn_guardar.click()
    assert "Ya hay otro corte" in p.lbl_error.text()


@pytest.mark.parametrize("tecla, esperado", [("Key_Return", True), ("Key_S", True),
                                             ("Key_N", False), ("Key_Escape", False)])
def test_confirmacion_con_teclado(pantalla, tecla, esperado):
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    def contestar():
        caja = QApplication.activeModalWidget()
        QTest.keyClick(caja, getattr(Qt, tecla))

    QTimer.singleShot(0, contestar)
    assert pantalla.confirmar("¿Cambiar?", si="&Sí, cambiar", si_por_defecto=True) is esperado


# --- paneles ajustables y vista de tabla ---------------------------------------
def test_paneles_ajustables_y_se_recuerdan(qapp, con, ventana, pantalla):
    from control_interno.repos import configuracion
    assert ventana.divisor.count() == 2           # barra lateral | contenido
    assert pantalla.contenido.count() == 2        # lista | formulario
    ventana.divisor.setSizes([300, 900])
    ventana.divisor.guardar()
    assert configuracion.leer(con, "ui_divisor_lateral")
    otra = VentanaPrincipal(con)
    assert otra.divisor.sizes()[0] == ventana.divisor.sizes()[0]
    otra.close()


def test_vista_tabla_muestra_mas_columnas_y_formulario_emergente(pantalla, con):
    p = pantalla
    _capturar(p)
    p.btn_guardar.click()
    assert p.tabla.isColumnHidden(4)              # Efectivo oculto en la vista lateral
    p.btn_vista.click()
    assert p.vista_tabla
    assert not p.tabla.isColumnHidden(4) and not p.tabla.isColumnHidden(9)
    assert p.contenido.count() == 1               # el formulario ya no está al lado
    # Nuevo corte abre la ventana emergente
    p.btn_nuevo.click()
    assert p.dialogo.isVisible()
    assert p.dialogo.windowTitle() == "Nuevo corte"
    _capturar(p)
    p.btn_guardar.click()                         # Vespertino
    assert not p.dialogo.isVisible()              # se cierra al guardar
    assert p.tabla.rowCount() == 2


def test_doble_clic_abre_para_editar_y_esc_cierra(pantalla, con):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    p = pantalla
    _capturar(p)
    p.btn_guardar.click()
    p.btn_vista.click()
    p.tabla.selectRow(0)
    assert not p.dialogo.isVisible()              # un clic solo selecciona
    p.tabla.cellDoubleClicked.emit(0, 0)
    assert p.dialogo.isVisible()
    assert p.dialogo.windowTitle() == "Editar corte"
    assert p.txt_ventas.text() == "8,678.50"
    QTest.keyClick(p.dialogo, Qt.Key_Escape)
    assert not p.dialogo.isVisible()


def test_la_vista_elegida_se_recuerda(pantalla, con, ventana):
    pantalla.btn_vista.click()
    otra = VentanaPrincipal(con)
    assert otra.pestanas.widget(0).vista_tabla
    otra.pestanas.widget(0).btn_vista.click()     # regresar a lateral
    assert otra.pestanas.widget(0).contenido.count() == 2
    otra.close()


# --- teclado ---------------------------------------------------------------------
@pytest.fixture
def visible(qapp, ventana, pantalla):
    ventana.show()
    ventana.activateWindow()
    qapp.processEvents()
    return pantalla


def _tecla(qapp, widget, tecla, mod=None):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    QTest.keyClick(widget, getattr(Qt, tecla), mod or Qt.NoModifier)
    qapp.processEvents()


def test_boton_de_vista_es_icono(pantalla):
    assert pantalla.btn_vista.text() == ""
    assert not pantalla.btn_vista.icon().isNull()
    assert "Ctrl+T" in pantalla.btn_vista.toolTip()


def test_doble_clic_en_una_celda_enfoca_ese_dato(qapp, visible, con):
    p = visible
    _capturar(p)
    p.btn_guardar.click()
    p.btn_vista.click()
    for columna, campo in [(5, p.txt_tarjeta), (9, p.txt_concepto), (1, p.cmb_turno),
                           (10, p.txt_ventas)]:
        p.tabla.cellDoubleClicked.emit(0, columna)
        qapp.processEvents()
        assert p.dialogo.isVisible()
        assert qapp.focusWidget() is campo, columna
        p.dialogo.reject()


def test_enter_pasa_al_siguiente_campo_y_en_concepto_guarda(qapp, visible, con):
    from PySide6.QtCore import Qt
    p = visible
    p.cajero.setEditText("Ana López")
    p.txt_ventas.setFocus()
    p.txt_ventas.setText("100")
    _tecla(qapp, p.txt_ventas, "Key_Return")
    assert qapp.focusWidget() is p.txt_efectivo
    p.txt_efectivo.setText("100")
    p.txt_concepto.setFocus()
    _tecla(qapp, p.txt_concepto, "Key_Return")
    assert con.execute("SELECT COUNT(*) FROM registro_diario").fetchone()[0] == 1


def test_atajos_de_la_pantalla(qapp, visible, con):
    from PySide6.QtCore import Qt
    p = visible
    _capturar(p)
    p.txt_ventas.setFocus()
    _tecla(qapp, p.txt_ventas, "Key_S", Qt.ControlModifier)          # Ctrl+S guarda
    assert con.execute("SELECT COUNT(*) FROM registro_diario").fetchone()[0] == 1
    p.txt_ventas.setFocus()
    p.txt_ventas.setText("5")
    _tecla(qapp, p.txt_ventas, "Key_Escape")                          # Esc cancela
    assert p.txt_ventas.text() == ""
    _tecla(qapp, p.tabla, "Key_T", Qt.ControlModifier)                # Ctrl+T cambia la vista
    assert p.vista_tabla
    mes = p.mes
    _tecla(qapp, p.tabla, "Key_Left", Qt.AltModifier)                 # Alt+← mes anterior
    assert p.mes != mes
    _tecla(qapp, p.tabla, "Key_Right", Qt.AltModifier)
    assert p.mes == mes
    p.tabla.setFocus()
    p.tabla.selectRow(0)
    _tecla(qapp, p.tabla, "Key_Return")                               # Enter abre la fila
    assert p.dialogo.isVisible() and p.lbl_form.text() == "Editar corte"
    p.txt_ventas.setText("9000")
    _tecla(qapp, p.txt_ventas, "Key_S", Qt.ControlModifier)          # Ctrl+S en la ventana
    assert not p.dialogo.isVisible()
    assert con.execute("SELECT total_ventas FROM registro_diario").fetchone()[0] == 900000
    _tecla(qapp, p.tabla, "Key_N", Qt.ControlModifier)                # Ctrl+N abre nuevo
    assert p.dialogo.isVisible() and p.lbl_form.text() == "Nuevo corte"
    _tecla(qapp, p.dialogo, "Key_Escape")
    assert not p.dialogo.isVisible()


def test_eliminar_corte_desde_el_formulario(pantalla, con):
    p = pantalla
    _capturar(p, efectivo="8000")                 # con faltante
    p.btn_guardar.click()
    assert not p.btn_eliminar.isVisibleTo(p)      # en un corte nuevo no se ofrece
    p.tabla.selectRow(0)
    assert p.btn_eliminar.isVisibleTo(p)
    preguntas = []
    p.confirmar = lambda texto, **kw: preguntas.append((texto, kw)) or False
    p.btn_eliminar.click()                        # contesta que no
    assert p.tabla.rowCount() == 1
    assert "también se quitará su incidencia" in preguntas[0][0].lower()
    assert not preguntas[0][1].get("si_por_defecto")  # Enter = no, para no borrar sin querer
    p.confirmar = lambda *a, **kw: True
    p.tabla.selectRow(0)
    p._eliminar()                                 # Supr
    assert p.tabla.rowCount() == 0
    assert con.execute("SELECT COUNT(*) FROM faltantes_caja").fetchone()[0] == 0
