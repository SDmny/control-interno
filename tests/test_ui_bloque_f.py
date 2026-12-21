"""Pantalla Reportes (RF-30, RF-31) manejada como lo haría el contador, con ratón y con teclado."""
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractItemView

from control_interno.repos import configuracion, datos_reporte, reportes
from control_interno.ui.modulos import base
from control_interno.ui.modulos.reportes import (
    MSG_NO_EXISTE,
    MSG_SIN_GUARDAR,
    MSG_SIN_LLENADO,
    MSG_SIN_SUCURSALES,
    PANEL_GRAFICAS,
    PANEL_HISTORIAL,
    Reportes,
)
from control_interno.ui.ventana_principal import VentanaPrincipal

from .datos_bloque_d import cargar


@pytest.fixture
def ventana(qapp, con):
    b = cargar(con, 2026, 8)  # cortes en julio y agosto de 2026
    v = VentanaPrincipal(con)
    v.b = b
    v.resize(1300, 820)
    v.show()
    v.activateWindow()
    qapp.processEvents()
    yield v
    v.close()


@pytest.fixture
def rep(ventana, qapp):
    p = next(p for p in ventana.pantallas if isinstance(p, Reportes))
    ventana.pestanas.setCurrentWidget(p)
    qapp.processEvents()
    return p


def _respuestas(monkeypatch, *valores):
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


def _escribir(tabla, fila, campo, texto):
    tabla.item(fila, tabla.columna(campo)).setText(texto)


def _tecla(qapp, widget, tecla, mod=Qt.NoModifier):
    QTest.keyClick(widget, tecla, mod)
    qapp.processEvents()


# --- al abrir --------------------------------------------------------------------------
def test_abre_en_el_ultimo_mes_con_el_informe_completo(rep):
    assert (rep.anio, rep.mes) == (2026, 8)
    assert rep.tipo.clave == "INFORME_FINANCIERO"
    assert list(rep.tablas) == ["cuentas_cobrar", "cuentas_pagar", "sueldos", "otros_administrativos"]
    assert rep.fila_plantilla.isVisibleTo(rep)


def test_recuerda_el_ultimo_tipo_elegido(con, qapp):
    cargar(con, 2026, 8)
    configuracion.escribir(con, "ui_reportes_tipo", "SUELDOS")
    p = Reportes(con)
    assert p.tipo.clave == "SUELDOS" and list(p.tablas) == ["sueldos"]


def test_tipo_sin_llenado_lo_dice_y_apaga_los_botones(rep):
    rep.elegir_tipo("ANALITICOS_VENTAS")
    assert rep.tablas == {}
    assert rep.lbl_sin_llenado.isVisibleTo(rep) and rep.lbl_sin_llenado.text() == MSG_SIN_LLENADO
    assert not rep.btn_guardar.isEnabled() and not rep.btn_copiar.isEnabled()
    assert not rep.fila_plantilla.isVisibleTo(rep)


def test_estado_dice_que_meses_faltan(rep):
    assert "faltan datos" in rep.lbl_estado.text()  # nadie ha capturado costo y gastos
    rep.elegir_tipo("CUENTAS_COBRAR")
    assert "el periodo está completo" in rep.lbl_estado.text()


# --- RF-31: formulario de llenado --------------------------------------------------------
def test_capturar_y_guardar_con_ctrl_s(rep, con, qapp):
    tabla = rep.tablas["cuentas_cobrar"]
    _escribir(tabla, 0, "concepto", "Cliente A")
    _escribir(tabla, 0, "importe", "1500")
    _escribir(tabla, 0, "fecha", "30/9/2026")
    assert tabla.item(0, tabla.columna("importe")).text() == "1,500.00"
    assert tabla.item(0, tabla.columna("fecha")).text() == "30/09/2026"
    assert tabla.rowCount() == 2  # siempre queda un renglón vacío al final
    assert rep.pestanas.tabText(0).endswith("•") and not rep.pestanas.tabText(1).endswith("•")
    tabla.setFocus()
    _tecla(qapp, tabla, Qt.Key_S, Qt.ControlModifier)
    f = datos_reporte.listar(con, "2026-08", "cuentas_cobrar")[0]
    assert (f["concepto"], f["importe"], f["fecha"]) == ("Cliente A", 150000, "2026-09-30")
    assert not rep.sucio and not rep.pestanas.tabText(0).endswith("•")


def test_campo_obligatorio_vacio_se_marca_en_rojo_y_no_guarda(rep, con):
    tabla = rep.tablas["sueldos"]
    _escribir(tabla, 0, "importe", "abc")
    assert rep.lbl_error.isVisibleTo(rep)
    assert tabla.item(0, 0).toolTip() == datos_reporte.MSG_OBLIGATORIO
    assert not rep.guardar()
    assert rep.pestanas.currentWidget() is tabla  # lleva al error
    assert (tabla.currentRow(), tabla.currentColumn()) == (0, tabla.columna("concepto"))
    assert datos_reporte.listar(con, "2026-08", "sueldos") == []
    _escribir(tabla, 0, "concepto", "Nómina")
    _escribir(tabla, 0, "importe", "2500")
    assert rep.guardar() and not rep.lbl_error.isVisibleTo(rep)


def test_enter_pasa_a_la_celda_siguiente_como_en_excel(rep, qapp):
    tabla = rep.tablas["cuentas_pagar"]
    tabla.setFocus()
    tabla.setCurrentCell(0, 0)
    _tecla(qapp, tabla, Qt.Key_Return)          # abre la celda
    assert tabla.state() == QAbstractItemView.EditingState
    editor = qapp.focusWidget()
    QTest.keyClicks(editor, "Proveedor X")
    _tecla(qapp, editor, Qt.Key_Return)         # guarda y pasa a la derecha
    assert tabla.item(0, 0).text() == "Proveedor X"
    assert (tabla.currentRow(), tabla.currentColumn()) == (0, 1)
    tabla.setCurrentCell(0, tabla.columnCount() - 1)
    _tecla(qapp, tabla, Qt.Key_Return)
    _tecla(qapp, qapp.focusWidget(), Qt.Key_Return)
    assert (tabla.currentRow(), tabla.currentColumn()) == (1, 0)  # al renglón siguiente


def test_ctrl_n_va_al_renglon_nuevo_y_supr_quita(rep, qapp):
    tabla = rep.tablas["cuentas_cobrar"]
    _escribir(tabla, 0, "concepto", "A")
    _escribir(tabla, 1, "concepto", "B")
    tabla.setFocus()
    _tecla(qapp, tabla, Qt.Key_N, Qt.ControlModifier)
    assert tabla.currentRow() == 2 and tabla.currentColumn() == 0
    tabla.setCurrentCell(0, 0)
    _tecla(qapp, tabla, Qt.Key_Delete)
    assert [t["concepto"] for t in tabla.textos()] == ["B", ""]


def test_cambiar_de_mes_con_cambios_pregunta_si_se_guardan(rep, con, monkeypatch, qapp):
    preguntas = _respuestas(monkeypatch, True)
    _escribir(rep.tablas["sueldos"], 0, "concepto", "Bono")
    rep.setFocus()
    _tecla(qapp, rep, Qt.Key_Left, Qt.AltModifier)
    assert preguntas == [MSG_SIN_GUARDAR]
    assert (rep.anio, rep.mes) == (2026, 7)
    assert [f["concepto"] for f in datos_reporte.listar(con, "2026-08", "sueldos")] == ["Bono"]


def test_cambio_con_error_no_deja_cambiar_de_tipo(rep, monkeypatch):
    _respuestas(monkeypatch, True)
    _escribir(rep.tablas["sueldos"], 0, "importe", "-3")
    rep.elegir_tipo("ESTADO_RESULTADOS")
    assert rep.tipo.clave == "INFORME_FINANCIERO" and rep.sucio  # se queda para corregir


def test_no_guardar_descarta_al_cambiar(rep, con, monkeypatch):
    _respuestas(monkeypatch, False)
    _escribir(rep.tablas["sueldos"], 0, "concepto", "Bono")
    rep.mover_mes(1)
    assert (rep.anio, rep.mes) == (2026, 9)
    assert datos_reporte.listar(con, "2026-08", "sueldos") == []


def test_esc_descarta_con_confirmacion(rep, monkeypatch, qapp):
    preguntas = _respuestas(monkeypatch, True)
    tabla = rep.tablas["cuentas_cobrar"]
    _escribir(tabla, 0, "concepto", "Borrador")
    tabla.setFocus()
    _tecla(qapp, tabla, Qt.Key_Escape)
    assert len(preguntas) == 1
    assert rep.tablas["cuentas_cobrar"].textos() == [{"concepto": "", "fecha": "", "importe": "", "nota": ""}]


def test_copiar_mes_anterior(rep, con, monkeypatch, qapp):
    preguntas = _respuestas(monkeypatch, True)
    datos_reporte.reemplazar(con, "2026-07", "cuentas_pagar", [("Renta", 800000, None)])
    rep.pestanas.setCurrentWidget(rep.tablas["cuentas_pagar"])
    rep.tablas["cuentas_pagar"].setFocus()
    _tecla(qapp, rep.tablas["cuentas_pagar"], Qt.Key_C, Qt.ControlModifier | Qt.ShiftModifier)
    assert preguntas == []  # la pestaña estaba vacía: no pregunta
    assert rep.tablas["cuentas_pagar"].textos()[0]["importe"] == "8,000.00"
    assert rep.sucio  # queda para revisar y guardar
    rep.guardar()
    assert [f["concepto"] for f in datos_reporte.listar(con, "2026-08", "cuentas_pagar")] == ["Renta"]


def test_copiar_sin_datos_del_mes_anterior_avisa(rep, monkeypatch):
    avisos = _avisos(monkeypatch)
    rep.copiar_mes_anterior()
    assert avisos and "no tiene datos" in avisos[0]


def test_ctrl_pgdown_cambia_de_pestana(rep, qapp):
    rep.tablas["cuentas_cobrar"].setFocus()
    _tecla(qapp, rep.tablas["cuentas_cobrar"], Qt.Key_PageDown, Qt.ControlModifier)
    assert rep.pestanas.currentWidget() is rep.tablas["cuentas_pagar"]


# --- RF-30: generar --------------------------------------------------------------------
def test_generar_avisa_si_falta_informacion(rep, con, monkeypatch, tmp_path):
    preguntas = _respuestas(monkeypatch, False)
    assert rep.generar(str(tmp_path / "no.docx")) is None
    assert preguntas[0].startswith(reportes.MSG_INCOMPLETO) and "Agosto" in preguntas[0]
    assert not (tmp_path / "no.docx").exists()

    _respuestas(monkeypatch, True)
    ruta = rep.generar(str(tmp_path / "si.docx"))
    assert Path(ruta).exists()
    assert rep.tabla_historial.rowCount() == 1
    assert rep.tabla_historial.item(0, 1).text() == "Informe financiero completo"
    assert configuracion.leer(con, "ui_reportes_carpeta") == str(tmp_path)


def test_generar_guarda_antes_lo_capturado(rep, con, monkeypatch, tmp_path):
    _respuestas(monkeypatch, True)
    rep.elegir_tipo("CUENTAS_COBRAR")
    _escribir(rep.tablas["cuentas_cobrar"], 0, "concepto", "Cliente Z")
    assert rep.generar(str(tmp_path / "cc.docx"))
    assert [f["concepto"] for f in datos_reporte.listar(con, "2026-08", "cuentas_cobrar")] == ["Cliente Z"]


def test_sin_sucursales_no_genera(con, qapp, monkeypatch, tmp_path):
    avisos = _avisos(monkeypatch)
    p = Reportes(con)
    assert p.lbl_estado.text() == MSG_SIN_SUCURSALES
    assert p.generar(str(tmp_path / "x.docx")) is None and avisos == [MSG_SIN_SUCURSALES]


def test_portada_del_cliente(rep, con, tmp_path):
    from docx import Document
    Document().save(str(tmp_path / "portada.docx"))
    rep.poner_plantilla(str(tmp_path / "portada.docx"))
    assert configuracion.leer(con, "plantilla_informe") == str(tmp_path / "portada.docx")
    assert "portada.docx" in rep.lbl_plantilla.text()
    rep.poner_plantilla(None)
    assert "sencilla" in rep.lbl_plantilla.text()


# --- panel derecho ------------------------------------------------------------------------
def test_iconos_y_atajos_cambian_entre_graficas_e_historial(rep, con, qapp):
    rep.setFocus()
    _tecla(qapp, rep, Qt.Key_H, Qt.ControlModifier)
    assert rep.paneles.currentIndex() == PANEL_HISTORIAL and rep.btn_historial.isChecked()
    assert configuracion.leer(con, "ui_reportes_panel") == "historial"
    rep.btn_graficas.click()
    assert rep.paneles.currentIndex() == PANEL_GRAFICAS
    _tecla(qapp, rep, Qt.Key_H, Qt.ControlModifier)
    _tecla(qapp, rep, Qt.Key_G, Qt.ControlModifier | Qt.ShiftModifier)
    assert rep.paneles.currentIndex() == PANEL_GRAFICAS


def test_grafica_sigue_a_la_barra_lateral(rep, ventana):
    rep.cmb_grafica.setCurrentIndex(2)  # ganancia neta
    assert rep.figura.axes[0].get_title(loc="left") == "Ganancia neta 2026 de la empresa"
    rep.cambiar_contexto(ventana.b["s2"])
    assert rep.figura.axes[0].get_title(loc="left") == "Ganancia neta 2026 de Suc 2"
    assert "todas las sucursales" not in rep.figura.axes[0].get_title(loc="left")


def test_abrir_documento_que_ya_no_existe(rep, monkeypatch, tmp_path):
    _respuestas(monkeypatch, True)
    avisos = _avisos(monkeypatch)
    ruta = Path(rep.generar(str(tmp_path / "borrar.docx")))
    ruta.unlink()
    rep.cargar_historial()
    assert "no se encuentra" in rep.tabla_historial.item(0, 3).text()
    assert not rep.abrir_documento(0)
    assert avisos == [MSG_NO_EXISTE]


def test_esc_dentro_de_una_celda_solo_cancela_esa_celda(rep, monkeypatch, qapp):
    preguntas = _respuestas(monkeypatch, True)
    tabla = rep.tablas["cuentas_cobrar"]
    _escribir(tabla, 0, "concepto", "Guardado en pantalla")
    tabla.setFocus()
    tabla.setCurrentCell(0, tabla.columna("nota"))
    _tecla(qapp, tabla, Qt.Key_F2)
    QTest.keyClicks(qapp.focusWidget(), "a medias")
    _tecla(qapp, qapp.focusWidget(), Qt.Key_Escape)
    assert preguntas == []
    assert tabla.item(0, tabla.columna("nota")).text() == ""
    assert tabla.item(0, 0).text() == "Guardado en pantalla"
