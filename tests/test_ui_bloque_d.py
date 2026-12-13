"""Pantallas Corte del mes (RF-15 a RF-18) y Faltantes de caja (RF-24 a RF-27),
manejadas como lo haría el contador, con ratón y con teclado."""
from datetime import date

import pytest
from PySide6.QtCore import Qt

from control_interno.repos import cortes, faltantes
from control_interno.servicios.periodos import rango_mes
from control_interno.ui.modulos.corte_mes import COL_CAJERO, COL_CORTES, CorteMes
from control_interno.ui.modulos.faltantes import COL_NOTA, Faltantes
from control_interno.ui.ventana_principal import VentanaPrincipal

from .datos_bloque_d import cargar

HOY = date.today()
MES = rango_mes(HOY)


@pytest.fixture
def ventana(qapp, con):
    b = cargar(con, HOY.year, HOY.month)
    v = VentanaPrincipal(con)
    v.b = b
    yield v
    v.close()


def _elegir_sucursal(v, id_sucursal):
    for i in range(v.barra_lateral.count()):
        if v.barra_lateral.item(i).data(Qt.UserRole) == id_sucursal:
            v.barra_lateral.setCurrentRow(i)


def _pantalla(v, clase):
    p = next(p for p in v.pantallas if isinstance(p, clase))
    v.pestanas.setCurrentWidget(p)
    return p


def _textos(tabla, columna):
    m = tabla.model()
    return [m.index(r, columna).data() for r in range(m.rowCount())]


def _tecla(qapp, widget, tecla, mod=Qt.NoModifier):
    from PySide6.QtTest import QTest
    QTest.keyClick(widget, tecla, mod)
    qapp.processEvents()


@pytest.fixture
def visible(qapp, ventana):
    ventana.show()
    ventana.activateWindow()
    qapp.processEvents()
    return ventana


# --- Corte del mes ---------------------------------------------------------------
@pytest.fixture
def corte(ventana):
    _elegir_sucursal(ventana, None)
    return _pantalla(ventana, CorteMes)


def test_empresa_abre_en_el_ultimo_dia_de_todas(corte):
    p = corte
    dia = date(HOY.year, HOY.month, 12)
    assert p.rango.valores() == (dia, dia)
    assert _textos(p.tabla, 1) == ["Suc 1 Matutino", "Suc 2 Matutino", "Suc 2 Vespertino"]
    assert p.cmb_sucursal.isVisibleTo(p) and not p.cmb_turno.isVisibleTo(p)
    # fila de totales fija
    assert p.totales.item(0, 0).text() == "Total"
    assert p.totales.item(0, 7).text() == "$ 2,200.00"   # venta total del día
    assert p.lbl_conteo.text().startswith("3 cortes")


def test_elegir_sucursal_muestra_su_mes_completo(corte, ventana):
    p = corte
    p.cmb_sucursal.elegir(ventana.b["s1"])
    assert p.rango.valores() == MES
    assert len(_textos(p.tabla, 0)) == 3


def test_rango_invalido_avisa(corte):
    p = corte
    p.rango.poner(MES[1], MES[0])
    p.consultar()
    assert p.lbl_error.text() == "Rango de fechas inválido."
    assert p.modelo.rowCount() == 0


def test_sin_datos_avisa(corte):
    p = corte
    p.rango.poner(date(2000, 1, 1), date(2000, 1, 31))
    p.consultar()
    assert p.lbl_vacio.isVisibleTo(p)
    assert p.lbl_vacio.text() == "No existen registros diarios cargados para el periodo seleccionado."
    assert p.totales.item(0, 7).text() == "$ 0.00"


def test_sucursal_en_la_barra_lateral_filtra_por_turno(ventana):
    _elegir_sucursal(ventana, ventana.b["s1"])
    p = _pantalla(ventana, CorteMes)
    assert p.rango.valores() == MES
    assert p.cmb_turno.isVisibleTo(p) and not p.cmb_sucursal.isVisibleTo(p)
    p.cmb_turno.setCurrentIndex(p.cmb_turno.findText("Vespertino"))
    assert _textos(p.tabla, 1) == ["Suc 1 Vespertino"]
    assert [p.cmb_desglose.itemText(i) for i in range(p.cmb_desglose.count())] == \
        ["Cada corte", "Total por día", "Total por turno"]


def test_desglose_por_sucursal_y_doble_clic_muestra_el_detalle(corte, ventana):
    p = corte
    p.rango.poner(*MES)
    p.cmb_desglose.setCurrentIndex(p.cmb_desglose.findData("sucursal"))
    assert _textos(p.tabla, 1) == ["Suc 1", "Suc 2"]
    assert p.tabla.isColumnHidden(COL_CAJERO) and not p.tabla.isColumnHidden(COL_CORTES)
    p.abrir_fila(1)                                   # doble clic en Suc 2
    assert p.cmb_desglose.currentData() == "corte"
    assert p.cmb_sucursal.id_sucursal() == ventana.b["s2"]
    assert _textos(p.tabla, 1) == ["Suc 2 Matutino", "Suc 2 Vespertino"]


def test_doble_clic_en_un_corte_lo_abre_en_registro_diario(corte, ventana):
    p = corte
    p.abrir_fila(0)                                   # Suc 1 Matutino del día 12
    registro = ventana.pestanas.currentWidget()
    assert registro.titulo == "Registro diario"
    assert registro.contexto == ventana.b["s1"]
    assert registro.id_actual == ventana.b["ids"]["d3"]
    assert registro.txt_ventas.text() == "1,200.00"


def test_supr_elimina_el_corte_con_confirmacion(corte, ventana, con):
    p = corte
    preguntas = []
    p.confirmar = lambda texto, **kw: preguntas.append(texto) or True
    p.tabla.selectRow(0)
    p._eliminar_actual()
    assert "Suc 1" in preguntas[0] and "Faltantes de caja (por atender)" in preguntas[0]
    assert cortes.obtener(con, ventana.b["ids"]["d3"]) is None
    assert _textos(p.tabla, 1) == ["Suc 2 Matutino", "Suc 2 Vespertino"]


def test_exportar_la_vista(corte, tmp_path):
    import openpyxl
    p = corte
    ruta = p.exportar(str(tmp_path / "corte.xlsx"))
    hoja = openpyxl.load_workbook(ruta).active
    encabezados = [c.value for c in hoja[4]]
    assert encabezados[:3] == ["Fecha", "Sucursal / Turno", "Cajero"]
    assert "Cortes" not in encabezados                # columna oculta en el detalle
    assert hoja.cell(8, 1).value == "Total"


def test_teclado_en_corte_del_mes(qapp, visible):
    p = _pantalla(visible, CorteMes)
    qapp.processEvents()
    p.tabla.setFocus()
    _tecla(qapp, p.tabla, Qt.Key_F, Qt.ControlModifier)       # Ctrl+F: a los filtros
    assert qapp.focusWidget() is p.rango.desde
    p.tabla.setFocus()
    _tecla(qapp, p.tabla, Qt.Key_Left, Qt.AltModifier)        # Alt+←: mes anterior completo
    assert p.rango.valores()[0].day == 1 and p.rango.valores()[0] < MES[0]
    _tecla(qapp, p.tabla, Qt.Key_Right, Qt.AltModifier)
    assert p.rango.valores() == MES
    p.tabla.setFocus()
    p.tabla.selectRow(0)
    _tecla(qapp, p.tabla, Qt.Key_Return)                      # Enter abre el corte
    assert visible.pestanas.currentWidget().titulo == "Registro diario"


# --- Faltantes de caja -------------------------------------------------------------
@pytest.fixture
def falt(ventana):
    _elegir_sucursal(ventana, None)
    return _pantalla(ventana, Faltantes)


def _columna(tabla, c):
    return [tabla.item(r, c).text() for r in range(tabla.rowCount())]


def test_abre_con_por_atender_del_mes(falt):
    p = falt
    assert p.rango.valores() == MES
    assert p.cmb_estado.currentText() == "Por atender"
    assert _columna(p.tabla, 2) == ["Suc 1", "Suc 2", "Suc 1"]    # el mes anterior no sale
    assert _columna(p.tabla, 5) == ["$ 10.00", "-$ 5.00", "-$ 5.00"]
    assert p.lbl_resumen.text() == ("3 incidencias · Faltantes -$ 10.00 · Sobrantes $ 10.00 · "
                                    "Neto $ 0.00")


def test_sin_pendientes_avisa(falt, con):
    p = falt
    p.tabla.selectAll()
    p.confirmar = lambda *a, **kw: True
    p.marcar(faltantes.ATENDIDO)
    assert p.lbl_vacio.text() == "No hay faltantes por atender registrados en este mes."
    p.cmb_estado.setCurrentIndex(p.cmb_estado.findData(None))
    assert p.tabla.rowCount() == 3                     # los atendidos siguen ahí
    p.rango.poner(date(2000, 1, 1), date(2000, 1, 31))
    p.consultar()
    assert p.lbl_vacio.text() == "No se encontraron diferencias de caja en el periodo especificado."


def test_formulario_cambia_estado_y_nota(falt, con):
    p = falt
    p.tabla.selectRow(1)
    assert p.lbl_origen.text() == "Suc 2 · Matutino"
    assert p.lbl_cajero.text() == "Luis Pérez"
    p.cmb_estado_form.setCurrentIndex(p.cmb_estado_form.findData(faltantes.ATENDIDO))
    p.txt_nota.setText("Se descontó en nómina")
    p.btn_guardar.click()
    assert p.tabla.rowCount() == 2                     # ya no está por atender
    f = faltantes.listar(con, faltantes.Filtro(*MES, estado=faltantes.ATENDIDO))[0]
    assert f["nota"] == "Se descontó en nómina"


def test_cambio_masivo_con_casillas(falt, con):
    p = falt
    preguntas = []
    p.confirmar = lambda texto, **kw: preguntas.append((texto, kw)) or True
    p.tabla.item(0, 0).setCheckState(Qt.Checked)
    p.tabla.item(2, 0).setCheckState(Qt.Checked)
    assert p.lbl_seleccion.text() == "2 elegidas"
    assert p.marcar(faltantes.ATENDIDO) == 2
    assert preguntas[0][0].startswith("¿Marcar 2 incidencias como Atendido?")
    assert _columna(p.tabla, 2) == ["Suc 2"]
    # reversible: se regresan a Por atender
    p.cmb_estado.setCurrentIndex(p.cmb_estado.findData(faltantes.ATENDIDO))
    p.tabla.selectAll()
    assert p.marcar(faltantes.POR_ATENDER) == 2


def test_cancelar_en_la_confirmacion_no_cambia_nada(falt, con):
    p = falt
    p.confirmar = lambda *a, **kw: False
    p.tabla.selectAll()
    assert p.marcar(faltantes.ATENDIDO) == 0
    assert p.tabla.rowCount() == 3


def test_sucursal_de_la_barra_lateral_filtra(ventana):
    _elegir_sucursal(ventana, ventana.b["s2"])
    p = _pantalla(ventana, Faltantes)
    assert not p.cmb_sucursal.isVisibleTo(p)
    assert _columna(p.tabla, 2) == ["Suc 2"]


def test_quincenas_y_tipo(falt):
    p = falt
    p.quincena(1)
    assert p.rango.valores()[0].day == 16
    assert p.tabla.rowCount() == 0
    p.quincena(0)
    p.cmb_tipo.setCurrentIndex(p.cmb_tipo.findData("sobrante"))
    assert _columna(p.tabla, 6) == ["Sobrante"]


def test_vista_tabla_doble_clic_en_nota(qapp, falt):
    p = falt
    p.btn_vista.click()
    assert not p.tabla.isColumnHidden(COL_NOTA)
    p.tabla.cellDoubleClicked.emit(0, COL_NOTA)
    qapp.processEvents()
    assert p.dialogo.isVisible()
    assert qapp.focusWidget() is p.txt_nota
    p.txt_nota.setText("Revisar con el cajero")
    p.guardar()
    assert not p.dialogo.isVisible()
    p.cmb_estado.setCurrentIndex(p.cmb_estado.findData(None))
    assert "Revisar con el cajero" in _columna(p.tabla, COL_NOTA)


def test_ver_el_corte_desde_la_incidencia(falt, ventana):
    p = falt
    p.tabla.selectRow(1)
    p.ver_corte()
    registro = ventana.pestanas.currentWidget()
    assert registro.titulo == "Registro diario"
    assert registro.id_actual == ventana.b["ids"]["d4"]


def test_exportar_faltantes(falt, tmp_path):
    import openpyxl
    hoja = openpyxl.load_workbook(falt.exportar(str(tmp_path / "f.xlsx"))).active
    assert [c.value for c in hoja[4]][:5] == ["Fecha", "Sucursal", "Turno", "Cajero", "Importe"]
    assert hoja["E5"].value == 10.0 and hoja["E7"].value == -5.0
    assert hoja["A8"].value == "Neto"


def test_teclado_en_faltantes(qapp, visible, con):
    p = _pantalla(visible, Faltantes)
    p.confirmar = lambda *a, **kw: True
    qapp.processEvents()
    p.tabla.setFocus()
    p.tabla.selectRow(0)
    _tecla(qapp, p.tabla, Qt.Key_Space)                       # Espacio marca la casilla
    assert p.tabla.item(0, 0).checkState() == Qt.Checked
    _tecla(qapp, p.tabla, Qt.Key_M, Qt.ControlModifier)       # Ctrl+M: marcar como atendido
    assert p.tabla.rowCount() == 2
    p.tabla.setFocus()
    p.tabla.selectRow(0)
    _tecla(qapp, p.tabla, Qt.Key_T, Qt.ControlModifier)       # Ctrl+T: tabla completa
    assert p.vista_tabla
    p.tabla.clearSelection()
    p.tabla.selectRow(0)
    _tecla(qapp, p.tabla, Qt.Key_F2)                          # F2 abre la ventana
    assert p.dialogo.isVisible()
    _tecla(qapp, p.dialogo, Qt.Key_Escape)                    # Esc la cierra
    assert not p.dialogo.isVisible()
    p.btn_vista.click()


def test_carga_por_bloques(qapp):
    from control_interno.ui.modulos.corte_mes import BLOQUE, ModeloCorte
    m = ModeloCorte()
    m.poner([{"id_registro": i} for i in range(BLOQUE * 2 + 50)], "")
    assert m.rowCount() == BLOQUE
    assert m.canFetchMore()
    m.fetchMore()
    m.fetchMore()
    assert m.rowCount() == BLOQUE * 2 + 50
    assert not m.canFetchMore()
