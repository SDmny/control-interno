"""Pantallas Concentrado anual (RF-20 a RF-23) y Estado de resultados (RF-28, RF-29),
manejadas como lo haría el contador, con ratón y con teclado."""
from datetime import date

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog

from control_interno.repos import concentrado, resultados
from control_interno.servicios.periodos import mover_mes
from control_interno.ui.modulos import base
from control_interno.ui.modulos.concentrado_anual import COL_TOTAL, ConcentradoAnual
from control_interno.ui.modulos.corte_mes import CorteMes
from control_interno.ui.modulos.estado_resultados import (
    COL_COSTO,
    COL_UTILIDAD,
    COL_VENTAS,
    EstadoResultados,
)
from control_interno.ui.ventana_principal import VentanaPrincipal
from control_interno.ui.widgets import dialogo_importe

from .datos_bloque_d import cargar

HOY = date.today()
ANTERIOR = mover_mes(HOY, -1)


@pytest.fixture
def ventana(qapp, con):
    b = cargar(con, HOY.year, HOY.month)
    v = VentanaPrincipal(con)
    v.b = b
    yield v
    v.close()


@pytest.fixture
def visible(qapp, ventana):
    ventana.show()
    ventana.activateWindow()
    qapp.processEvents()
    return ventana


def _pantalla(v, clase):
    p = next(p for p in v.pantallas if isinstance(p, clase))
    v.pestanas.setCurrentWidget(p)
    return p


def _elegir_sucursal(v, id_sucursal):
    for i in range(v.barra_lateral.count()):
        if v.barra_lateral.item(i).data(Qt.UserRole) == id_sucursal:
            v.barra_lateral.setCurrentRow(i)


def _tecla(qapp, widget, tecla, mod=Qt.NoModifier):
    from PySide6.QtTest import QTest
    QTest.keyClick(widget, tecla, mod)
    qapp.processEvents()


def _respuestas(monkeypatch, *valores):
    """Contesta las preguntas sí/no en el orden dado y guarda el texto de cada una."""
    preguntas = []
    pendientes = list(valores)

    def confirmar(self, pregunta, si="&Sí", si_por_defecto=False):
        preguntas.append(pregunta)
        return pendientes.pop(0) if pendientes else False

    monkeypatch.setattr(base.Pantalla, "confirmar", confirmar)
    return preguntas


def _avisos(monkeypatch):
    textos = []
    monkeypatch.setattr(base.Pantalla, "mostrar_aviso", lambda self, t: textos.append(t))
    return textos


def _celda(p, fila, columna):
    return p.tabla.item(fila, columna).text()


def _fila_de(p, nombre):
    return next(r for r in range(p.tabla.rowCount()) if p.tabla.item(r, 0).text() == nombre)


# --- Concentrado anual --------------------------------------------------------------
@pytest.fixture
def concentrado_(ventana):
    p = _pantalla(ventana, ConcentradoAnual)
    p.spn_anio.setValue(HOY.year)
    return p


def test_concentrado_empresa_muestra_sucursales_meses_y_totales(concentrado_):
    p = concentrado_
    assert [p.tabla.item(r, 0).text() for r in range(p.tabla.rowCount())] == ["Suc 1", "Suc 2", "Total"]
    assert p.tabla.columnCount() == COL_TOTAL + 1
    r = _fila_de(p, "Suc 1")
    assert _celda(p, r, HOY.month) == "4,000.00"
    assert _celda(p, r, COL_TOTAL).replace(",", "") != ""
    assert p.tabla.item(r, 1).text() in ("0.00", "1,000.00", "4,000.00")  # enero: sin ventas o cortes del mes anterior


def test_concentrado_sucursal_desglosa_por_turno(visible):
    p = _pantalla(visible, ConcentradoAnual)
    _elegir_sucursal(visible, visible.b["s1"])
    assert [p.tabla.item(r, 0).text() for r in range(p.tabla.rowCount())] == ["Matutino", "Vespertino", "Total"]
    assert p.tabla.horizontalHeaderItem(0).text() == "Turno"


def test_concentrado_cambia_de_vista_y_de_anio(concentrado_):
    p = concentrado_
    p.cmb_vista.setCurrentIndex(p.cmb_vista.findData("netas"))
    assert p.matriz.vista == "netas" and _celda(p, 0, HOY.month) == "—"  # sin gastos ni costo
    p.cmb_vista.setCurrentIndex(p.cmb_vista.findData("netas_pct"))
    assert "%" in _celda(p, 0, 1)
    p.mover_anio(-1)
    assert p.anio == HOY.year - 1
    assert all(_celda(p, r, c) in ("0.00 %", "—") for r in range(p.tabla.rowCount()) for c in (1, 6, 12))


def test_celdas_de_totales_no_se_editan(concentrado_, monkeypatch):
    p = concentrado_
    emitidos = []
    p.abrir_periodo.connect(lambda *a: emitidos.append(a))
    avisos = []
    p.aviso.connect(avisos.append)
    p.activar_celda(p.tabla.rowCount() - 1, HOY.month)   # fila de totales
    p.activar_celda(0, COL_TOTAL)                        # columna de total anual
    assert emitidos == [] and len(avisos) == 2 and "totales" in avisos[0]


def test_gasto_del_mes_actual_se_guarda_sin_preguntar(concentrado_, monkeypatch):
    p = concentrado_
    preguntas = _respuestas(monkeypatch)
    p.cmb_vista.setCurrentIndex(p.cmb_vista.findData("gastos"))
    r = _fila_de(p, "Suc 1")
    assert p.guardar_gasto(p.matriz.filas[r].id_sucursal, HOY.month, 120000)
    assert preguntas == []
    assert _celda(p, r, HOY.month) == "1,200.00" and _celda(p, p.tabla.rowCount() - 1, HOY.month) == "1,200.00"


def test_gasto_de_mes_anterior_pide_confirmacion(concentrado_, monkeypatch):
    p = concentrado_
    id_s = p.matriz.filas[0].id_sucursal
    preguntas = _respuestas(monkeypatch, False, True)
    anio = ANTERIOR.year
    p.spn_anio.setValue(anio)
    assert not p.guardar_gasto(id_s, ANTERIOR.month, 5000)  # cancela: la celda queda como estaba
    assert resultados.gastos_de(p.con, anio, ANTERIOR.month, id_s) == 0
    assert p.guardar_gasto(id_s, ANTERIOR.month, 5000)
    assert preguntas == ["Está modificando los gastos de un mes anterior. ¿Confirma esta acción?"] * 2
    assert resultados.gastos_de(p.con, anio, ANTERIOR.month, id_s) == 5000
    assert p.con.execute("SELECT COUNT(*) FROM bitacora WHERE accion = 'EDITAR_GASTOS_MES_ANTERIOR'"
                         ).fetchone()[0] == 1


def test_capturar_gasto_con_ventana_de_importe(concentrado_, monkeypatch):
    p = concentrado_
    _respuestas(monkeypatch)
    p.cmb_vista.setCurrentIndex(p.cmb_vista.findData("gastos"))
    monkeypatch.setattr(dialogo_importe.DialogoImporte, "exec", lambda self: self.campo.setText("350.50") or 1)
    p.activar_celda(0, HOY.month)
    assert _celda(p, 0, HOY.month) == "350.50"
    monkeypatch.setattr(dialogo_importe.DialogoImporte, "exec", lambda self: 0)  # cancelar
    p.activar_celda(0, HOY.month)
    assert _celda(p, 0, HOY.month) == "350.50"


def test_gastos_recalculan_ventas_netas(concentrado_, monkeypatch):
    p = concentrado_
    _respuestas(monkeypatch)
    id_s = p.matriz.filas[0].id_sucursal
    p.guardar_gasto(id_s, HOY.month, 100000)
    p.cmb_vista.setCurrentIndex(p.cmb_vista.findData("netas"))
    assert _celda(p, 0, HOY.month) == "3,000.00"


def test_abrir_mes_actual_va_directo_al_corte_del_mes(visible, monkeypatch):
    p = _pantalla(visible, ConcentradoAnual)
    preguntas = _respuestas(monkeypatch)
    p.spn_anio.setValue(HOY.year)
    p.activar_celda(_fila_de(p, "Suc 1"), HOY.month)
    corte = _pantalla(visible, CorteMes)
    assert preguntas == [] and visible.pestanas.currentWidget() is corte
    assert corte.rango.valores()[0] == date(HOY.year, HOY.month, 1)
    assert visible.barra_lateral.currentItem().data(Qt.UserRole) == visible.b["s1"]


def test_abrir_mes_anterior_advierte_antes(visible, monkeypatch):
    p = _pantalla(visible, ConcentradoAnual)
    preguntas = _respuestas(monkeypatch, False, True)
    p.spn_anio.setValue(ANTERIOR.year)
    fila = _fila_de(p, "Suc 1")
    p.activar_celda(fila, ANTERIOR.month)  # dice que no
    assert visible.pestanas.currentWidget() is p
    p.activar_celda(fila, ANTERIOR.month)  # dice que sí
    corte = _pantalla(visible, CorteMes)
    assert visible.pestanas.currentWidget() is corte
    assert corte.rango.valores() == (date(ANTERIOR.year, ANTERIOR.month, 1),
                                     corte.rango.valores()[1])
    assert preguntas == ["Va a modificar datos de un mes anterior. Los totales del año se recalcularán. "
                         "¿Continuar?"] * 2


def test_mes_cerrado_no_se_abre_ni_se_edita(concentrado_, monkeypatch):
    p = concentrado_
    avisos = _avisos(monkeypatch)
    emitidos = []
    p.abrir_periodo.connect(lambda *a: emitidos.append(a))
    p.con.execute("UPDATE registro_diario SET archivado = 1 WHERE fecha LIKE ?",
                  (f"{ANTERIOR.year}-{ANTERIOR.month:02d}-%",))
    p.spn_anio.setValue(ANTERIOR.year)
    assert not p.abrir_mes(ANTERIOR.month, p.matriz.filas[0].id_sucursal)
    assert not p.guardar_gasto(p.matriz.filas[0].id_sucursal, ANTERIOR.month, 1)
    assert emitidos == [] and len(avisos) == 2
    assert all(a.startswith("Este mes pertenece a un ejercicio cerrado") for a in avisos)


def test_concentrado_se_actualiza_cuando_cambian_los_cortes(visible):
    from control_interno.repos import cortes
    p = _pantalla(visible, ConcentradoAnual)
    p.spn_anio.setValue(HOY.year)
    antes = _celda(p, _fila_de(p, "Suc 2"), HOY.month)
    from control_interno.servicios.corte import calcular_diferencia  # noqa: F401
    t = visible.b["turnos"]["s2m"]
    d = cortes.DatosCorte(id_sucursal=visible.b["s2"], id_turno=t, fecha=date(HOY.year, HOY.month, 1),
                          id_cajero=visible.b["luis"], ventas=100000, efectivo=100000)
    cortes.guardar(visible.con, d, hoy=HOY)
    p.recargar()
    assert _celda(p, _fila_de(p, "Suc 2"), HOY.month) != antes


def test_exportar_concentrado(concentrado_, tmp_path):
    import openpyxl
    ruta = concentrado_.exportar(str(tmp_path / "c.xlsx"))
    hoja = openpyxl.load_workbook(ruta).active
    assert [c.value for c in hoja[4]][:3] == ["Sucursal", "Ene", "Feb"]
    assert hoja.cell(7, 1).value == "Total"


def test_teclado_concentrado(qapp, visible):
    p = _pantalla(visible, ConcentradoAnual)
    p.spn_anio.setValue(HOY.year)
    qapp.processEvents()
    p.tabla.setFocus()
    _tecla(qapp, p.tabla, Qt.Key_Left, Qt.AltModifier)
    assert p.anio == HOY.year - 1
    _tecla(qapp, p.tabla, Qt.Key_Right, Qt.AltModifier)
    assert p.anio == HOY.year


# --- Estado de resultados -------------------------------------------------------------
@pytest.fixture
def estado(ventana):
    p = _pantalla(ventana, EstadoResultados)
    p.poner_periodo(HOY.year, HOY.month)
    p.consultar()
    return p


def test_estado_solo_en_vista_empresa(visible):
    p = _pantalla(visible, EstadoResultados)
    assert p.panel.isVisible() and p.btn_generar.isEnabled()
    _elegir_sucursal(visible, visible.b["s1"])
    assert not p.panel.isVisible() and not p.btn_generar.isEnabled()
    assert p.lbl_solo_empresa.isVisible()
    assert p.lbl_solo_empresa.text() == ("La generación de Estado de Resultados solo está disponible "
                                         "en el nivel general de la Empresa.")


def test_estado_abre_en_el_ultimo_mes_con_cortes(estado):
    assert (estado.anio, estado.mes) == (HOY.year, HOY.month)
    assert [estado.tabla.item(r, 0).text() for r in range(estado.tabla.rowCount())] == ["Suc 1", "Suc 2", "Total"]
    assert _celda(estado, 0, COL_VENTAS) == "$ 4,000.00"
    assert _celda(estado, 2, COL_VENTAS) == "$ 5,000.00"


def test_estado_captura_costo_y_gastos_y_calcula(estado):
    estado.tabla.selectRow(0)
    estado.txt_costo.setText("1500")
    estado.txt_gastos.setText("500")
    assert estado.txt_utilidad.text() == "2,000.00" and estado.lbl_porcentaje.text() == "50.00 %"
    estado.guardar()
    assert _celda(estado, 0, COL_UTILIDAD) == "$ 2,000.00"
    assert estado.lbl_resumen.text().startswith("1 de 2")


def test_estado_importe_invalido_se_marca(estado):
    estado.tabla.selectRow(0)
    estado.txt_costo.setText("abc")
    estado.guardar()
    assert estado.lbl_error_form.text() == "Ingrese un importe válido igual o mayor a cero."
    assert estado.con.execute("SELECT COUNT(*) FROM resultado_mensual").fetchone()[0] == 0


def test_cifra_manual_si_se_conserva(estado, monkeypatch):
    preguntas = _respuestas(monkeypatch, True)
    estado.tabla.selectRow(0)
    estado.txt_ventas.setText("5000")
    estado._al_salir("ventas")
    assert preguntas == ["Ha alterado un valor calculado automáticamente. ¿Desea conservar la cifra "
                         "manual introducida?"]
    assert estado.txt_ventas.property("manual") is True and estado.txt_utilidad.text() == "5,000.00"
    estado.guardar()
    fila = estado.filas[0]
    assert fila["ventas"] == 500000 and fila["ventas_manual"] and fila["ventas_calculadas"] == 400000
    assert estado.tabla.item(0, COL_VENTAS).background().color().name().upper() == "#DDF7F5"
    assert estado.tabla.item(0, 0).background().color().name().upper() != "#DDF7F5"


def test_cifra_manual_cancelada_restaura_la_calculada(estado, monkeypatch):
    _respuestas(monkeypatch, False)
    estado.tabla.selectRow(0)
    estado.txt_utilidad.setText("123")
    estado._al_salir("utilidad")
    assert estado.txt_utilidad.text() == "4,000.00" and estado.manual["utilidad"] is None
    assert estado.txt_utilidad.property("manual") is False


def test_cifra_igual_a_la_calculada_no_pregunta(estado, monkeypatch):
    preguntas = _respuestas(monkeypatch)
    estado.tabla.selectRow(0)
    estado.txt_ventas.setText("4,000.00")
    estado._al_salir("ventas")
    assert preguntas == [] and estado.manual["ventas"] is None


def test_restaurar_calculadas(estado, monkeypatch):
    _respuestas(monkeypatch, True)
    estado.tabla.selectRow(0)
    estado.txt_ventas.setText("9000")
    estado._al_salir("ventas")
    estado.guardar()
    estado.tabla.selectRow(0)
    assert estado.txt_ventas.text() == "9,000.00"
    estado.restaurar_calculadas()
    estado.guardar()
    assert not estado.filas[0]["ventas_manual"] and _celda(estado, 0, COL_VENTAS) == "$ 4,000.00"


def test_mes_anterior_pide_confirmacion_al_guardar(estado, monkeypatch):
    preguntas = _respuestas(monkeypatch, False, True)
    estado.poner_periodo(ANTERIOR.year, ANTERIOR.month)
    estado.consultar()
    estado.tabla.selectRow(0)
    estado.txt_gastos.setText("100")
    estado.guardar()
    assert estado.con.execute("SELECT COUNT(*) FROM resultado_mensual").fetchone()[0] == 0
    estado.guardar()
    assert preguntas == ["Está modificando los gastos de un mes anterior. ¿Confirma esta acción?"] * 2
    assert estado.con.execute("SELECT COUNT(*) FROM resultado_mensual").fetchone()[0] == 1


def test_generar_documento(estado, monkeypatch, tmp_path):
    from docx import Document
    avisos = _avisos(monkeypatch)
    ruta = str(tmp_path / "er.docx")
    assert estado.generar(ruta) is None and "Complete el costo" in avisos[0] and "Suc 1" in avisos[0]
    for fila in range(2):
        estado.tabla.selectRow(fila)
        estado.txt_costo.setText("100")
        estado.guardar()
    assert estado.generar(ruta) == ruta
    celdas = [c.text for t in Document(ruta).tables for r in t.rows for c in r.cells]
    assert "$ 4,000.00" in celdas and "Total" in celdas
    assert estado.con.execute("SELECT COUNT(*) FROM estado_resultados").fetchone()[0] == 1


def test_generar_desde_sucursal_no_se_permite(visible, monkeypatch, tmp_path):
    p = _pantalla(visible, EstadoResultados)
    avisos = _avisos(monkeypatch)
    _elegir_sucursal(visible, visible.b["s1"])
    assert p.generar(str(tmp_path / "x.docx")) is None and "nivel general" in avisos[0]


def test_navegar_meses_con_boton_y_teclado(qapp, visible):
    p = _pantalla(visible, EstadoResultados)
    p.poner_periodo(HOY.year, HOY.month)
    p.consultar()
    qapp.processEvents()
    p.tabla.setFocus()
    _tecla(qapp, p.tabla, Qt.Key_Left, Qt.AltModifier)
    assert (p.anio, p.mes) == (ANTERIOR.year, ANTERIOR.month)
    p.btn_siguiente.click()
    assert (p.anio, p.mes) == (HOY.year, HOY.month)


def test_teclado_estado_guardar_y_vista(qapp, visible, monkeypatch):
    p = _pantalla(visible, EstadoResultados)
    p.poner_periodo(HOY.year, HOY.month)
    p.consultar()
    p.tabla.setFocus()
    p.tabla.selectRow(0)
    _tecla(qapp, p.tabla, Qt.Key_Return)                 # Enter abre la fila: cursor en ventas
    qapp.processEvents()
    assert p.txt_ventas.hasFocus()
    p.txt_costo.setText("200")
    _tecla(qapp, p.txt_costo, Qt.Key_S, Qt.ControlModifier)  # Ctrl+S guarda
    assert p.filas[0]["costo"] == 20000
    _tecla(qapp, p.tabla, Qt.Key_T, Qt.ControlModifier)      # Ctrl+T: tabla completa
    assert p.vista_tabla and not p.tabla.isColumnHidden(COL_COSTO)
    p._doble_clic(0, COL_COSTO)                              # doble clic: ventana con el costo enfocado
    assert p.dialogo.isVisible()
    _tecla(qapp, p.txt_costo, Qt.Key_Escape)
    assert not p.dialogo.isVisible()
    _tecla(qapp, p.tabla, Qt.Key_T, Qt.ControlModifier)
    assert not p.vista_tabla and p.tabla.isColumnHidden(COL_COSTO)


def test_enter_pasa_al_siguiente_campo(qapp, visible):
    p = _pantalla(visible, EstadoResultados)
    p.poner_periodo(HOY.year, HOY.month)
    p.consultar()
    p._doble_clic(0, COL_COSTO)
    qapp.processEvents()
    assert p.txt_costo.hasFocus()
    _tecla(qapp, p.txt_costo, Qt.Key_Return)
    assert p.txt_gastos.hasFocus()
