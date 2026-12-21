"""Bloque F sin pantallas: formularios de llenado (RF-31), tipos de reporte, periodo incompleto
(RF-30) y gráficas."""
import sqlite3

import pytest
from docx import Document

from control_interno.informes import graficas, informe_financiero
from control_interno.informes.secciones import POR_CLAVE, SECCIONES, TIPOS, TIPOS_POR_CLAVE
from control_interno.repos import datos_reporte, empresa, reportes, sucursales, turnos
from control_interno.repos.datos_reporte import Renglon


# --- datos ------------------------------------------------------------------------
def _venta(con, id_sucursal, id_turno, fecha, centavos):
    con.execute("INSERT INTO registro_diario (id_sucursal, id_turno, fecha, total_ventas, total_efectivo) "
                "VALUES (?, ?, ?, ?, ?)", (id_sucursal, id_turno, fecha, centavos, centavos))


def _resultado(con, anio, mes, id_sucursal, costo, gastos):
    con.execute("INSERT INTO resultado_mensual (anio, mes, id_sucursal, costo_mercancia, gastos_operacion) "
                "VALUES (?, ?, ?, ?, ?)", (anio, mes, id_sucursal, costo, gastos))


@pytest.fixture
def datos(con):
    """Dos sucursales con ventas de julio y agosto; costo y gastos completos solo en agosto."""
    empresa.guardar(con, "Farmacia Prueba")
    s1, s2 = sucursales.crear(con, "Suc 1"), sucursales.crear(con, "Suc 2")
    t = {"1m": turnos.crear(con, s1, "Matutino"), "1v": turnos.crear(con, s1, "Vespertino"),
         "2m": turnos.crear(con, s2, "Matutino")}
    for mes in (7, 8):
        _venta(con, s1, t["1m"], f"2026-{mes:02d}-03", 1_000_000)
        _venta(con, s1, t["1v"], f"2026-{mes:02d}-03", 400_000)
        _venta(con, s2, t["2m"], f"2026-{mes:02d}-04", 500_000)
    _resultado(con, 2026, 8, s1, 600_000, 250_000)
    _resultado(con, 2026, 8, s2, 200_000, 100_000)
    _resultado(con, 2026, 7, s1, 600_000, 250_000)
    return {"s1": s1, "s2": s2, "t": t}


def _texto(doc):
    partes = [p.text for p in doc.paragraphs]
    for tabla in doc.tables:
        for fila in tabla.rows:
            partes += [c.text for c in fila.cells]
    return "\n".join(partes)


# --- RF-31: validación y guardado del llenado ------------------------------------------
def test_validar_ignora_renglones_vacios_y_convierte_tipos():
    renglones, errores = datos_reporte.validar([
        {"concepto": " Cliente A ", "importe": "$1,500.5", "fecha": "5/9/2026", "nota": "30 días"},
        {"concepto": "", "importe": "", "fecha": "", "nota": "  "},
        {"concepto": "Aviso", "importe": "", "fecha": "", "nota": ""},
    ])
    assert errores == []
    assert renglones == [Renglon("Cliente A", 150050, "30 días", "2026-09-05"), Renglon("Aviso")]


@pytest.mark.parametrize("fila, campo, mensaje", [
    ({"concepto": "", "importe": "100"}, "concepto", datos_reporte.MSG_OBLIGATORIO),
    ({"concepto": "", "nota": "sin concepto"}, "concepto", datos_reporte.MSG_OBLIGATORIO),
    ({"concepto": "A", "importe": "abc"}, "importe", datos_reporte.MSG_IMPORTE),
    ({"concepto": "A", "importe": "-5"}, "importe", datos_reporte.MSG_IMPORTE),
    ({"concepto": "A", "fecha": "31/02/2026"}, "fecha", datos_reporte.MSG_FECHA),
    ({"concepto": "A", "fecha": "mañana"}, "fecha", datos_reporte.MSG_FECHA),
])
def test_validar_marca_el_campo_con_error(fila, campo, mensaje):
    _, errores = datos_reporte.validar([{"concepto": "Bien"}, fila])
    assert [(e.fila, e.campo, e.mensaje) for e in errores] == [(1, campo, mensaje)]


def test_guardar_queda_ligado_al_periodo_y_conserva_el_orden(con):
    datos_reporte.reemplazar(con, "2026-08", "cuentas_pagar",
                             [Renglon("Proveedor B", 2000, None, "2026-09-10"), ("Proveedor A", 1000, "nota")])
    datos_reporte.reemplazar(con, "2026-09", "cuentas_pagar", [("Otro mes", 1, None)])
    filas = datos_reporte.listar(con, "2026-08", "cuentas_pagar")
    assert [(f["concepto"], f["importe"], f["fecha"]) for f in filas] == [
        ("Proveedor B", 2000, "2026-09-10"), ("Proveedor A", 1000, None)]
    assert datos_reporte.secciones_con_datos(con, "2026-08") == {"cuentas_pagar": 2}


def test_guardar_varias_secciones_es_todo_o_nada(con):
    datos_reporte.reemplazar(con, "2026-08", "sueldos", [("Nómina", 100, None)])
    with pytest.raises(sqlite3.IntegrityError):
        datos_reporte.guardar_secciones(con, "2026-08", {
            "sueldos": [Renglon("Nómina nueva", 200)],
            "cuentas_pagar": [Renglon("Mala", fecha="no es fecha")],  # la base la rechaza
        })
    assert [f["concepto"] for f in datos_reporte.listar(con, "2026-08", "sueldos")] == ["Nómina"]


def test_copiar_del_mes_anterior_incluye_fecha_y_cruza_el_anio(con):
    assert datos_reporte.periodo_anterior("2027-01") == "2026-12"
    datos_reporte.reemplazar(con, "2026-12", "cuentas_cobrar", [Renglon("Cliente", 500, "n", "2027-01-15")])
    assert datos_reporte.copiar_de(con, "2026-12", "2027-01", "cuentas_cobrar") == 1
    f = datos_reporte.listar(con, "2027-01", "cuentas_cobrar")[0]
    assert (f["concepto"], f["importe"], f["nota"], f["fecha"]) == ("Cliente", 500, "n", "2027-01-15")


# --- RF-30: tipos de reporte --------------------------------------------------------
def test_tipos_cubren_los_reportes_de_la_ers():
    nombres = {t.nombre for t in TIPOS}
    for ers in ("Estado de Resultados", "Informe de Ingresos", "Analíticos de Ventas", "Cuentas por Cobrar",
                "Informe de Egresos", "Gasto Anual Global", "Gasto Anual por Sucursal", "Cuentas por Pagar",
                "Sueldos y Prestaciones al Personal", "Otros Informes Administrativos"):
        assert ers in nombres
    assert TIPOS[0].completo and len(TIPOS[0].secciones) == len(SECCIONES)
    assert [s.clave for s in TIPOS_POR_CLAVE["INFORME_EGRESOS"].de_llenado()] == ["cuentas_pagar"]


def test_reporte_suelto_solo_trae_sus_secciones_y_no_usa_la_portada(con, datos, tmp_path):
    plantilla = Document()
    plantilla.add_paragraph("PORTADA DEL CLIENTE AGOSTO 2025")
    plantilla.save(str(tmp_path / "portada.docx"))
    datos_reporte.reemplazar(con, "2026-08", "cuentas_pagar", [Renglon("Proveedor A", 300000, None, "2026-09-15")])
    ruta = informe_financiero.generar(con, 2026, 8, tmp_path / "egresos.docx", tmp_path / "portada.docx",
                                      tipo="INFORME_EGRESOS")
    texto = _texto(Document(str(ruta)))
    assert "PORTADA DEL CLIENTE" not in texto
    assert "Informe de Egresos" in texto and "Gasto Anual Global" in texto
    assert "Proveedor A" in texto and "15/09/2026" in texto and "$ 3,000.00" in texto
    assert "Analíticos de ventas" not in texto and "Estado de Resultados" not in texto
    assert tuple(con.execute("SELECT tipo, periodo FROM reportes_generados").fetchone()) == (
        "INFORME_EGRESOS", "2026-08")


def test_informe_completo_usa_la_portada_y_trae_las_gráficas(con, datos, tmp_path):
    plantilla = Document()
    plantilla.add_paragraph("Empresa 2025 AGOSTO 2025")
    plantilla.save(str(tmp_path / "portada.docx"))
    ruta = informe_financiero.generar(con, 2026, 8, tmp_path / "inf.docx", tmp_path / "portada.docx")
    doc = Document(str(ruta))
    assert doc.paragraphs[0].text == "Farmacia Prueba 2026 AGOSTO 2026"
    assert len(doc.inline_shapes) == 3  # ganancia neta, ventas por turno y ventas por sucursal
    for s in SECCIONES:
        assert s.titulo in _texto(doc)


def test_estado_de_resultados_suelto_guarda_su_foto(con, datos, tmp_path):
    informe_financiero.generar(con, 2026, 8, tmp_path / "er.docx", tipo="ESTADO_RESULTADOS")
    assert con.execute("SELECT COUNT(*) FROM estado_resultados").fetchone()[0] == 1
    assert con.execute("SELECT tipo FROM reportes_generados").fetchone()[0] == "ESTADO_RESULTADOS"


def test_otros_informes_solo_muestra_las_columnas_que_usa(con, datos, tmp_path):
    datos_reporte.reemplazar(con, "2026-08", "otros_administrativos",
                             [Renglon("Inventario", nota="Se hará el 30 de septiembre")])
    doc = Document(str(informe_financiero.generar(con, 2026, 8, tmp_path / "o.docx",
                                                  tipo="OTROS_ADMINISTRATIVOS")))
    tabla = doc.tables[-1]
    assert [c.text for c in tabla.rows[0].cells] == ["Tema", "Detalle"]
    assert [c.text for c in tabla.rows[1].cells] == ["Inventario", "Se hará el 30 de septiembre"]
    assert POR_CLAVE["otros_administrativos"].columnas.importe is None


# --- RF-30: periodo incompleto --------------------------------------------------------
def test_periodo_completo_no_tiene_faltantes(con, datos):
    assert reportes.meses_faltantes(con, 2026, 8, ("estado_resultados",)) == {}
    assert reportes.meses_faltantes(con, 2026, 8, ("cuentas_cobrar",)) == {}


def test_faltan_gastos_de_un_mes_anterior(con, datos):
    faltan = reportes.meses_faltantes(con, 2026, 8, ("gasto_anual_global",))
    assert faltan == {7: ["Suc 2: sin costo y gastos capturados"]}  # enero a junio no cuentan


def test_sucursal_sin_ventas_en_el_mes(con, datos):
    s3 = sucursales.crear(con, "Suc 3")
    faltan = reportes.meses_faltantes(con, 2026, 8, ("analiticos_ventas",))
    assert faltan == {7: ["Suc 3: sin ventas"], 8: ["Suc 3: sin ventas"]}
    sucursales.cambiar_estado(con, s3, False)  # las inactivas no cuentan
    assert reportes.meses_faltantes(con, 2026, 8, ("analiticos_ventas",)) == {}


def test_año_sin_ventas(con, datos):
    assert reportes.meses_faltantes(con, 2025, 3, ("estado_resultados",)) == {3: ["sin ventas registradas"]}


def test_informe_incompleto_avisa_y_resalta(con, datos, tmp_path):
    doc = Document(str(informe_financiero.generar(con, 2026, 8, tmp_path / "g.docx",
                                                  tipo="GASTO_ANUAL_GLOBAL")))
    texto = _texto(doc)
    assert "Información incompleta" in texto
    assert "Julio: Suc 2: sin costo y gastos capturados." in texto
    tabla = doc.tables[0]
    julio = next(f for f in tabla.rows if f.cells[0].text == "Jul")
    assert 'w:fill="FFF1C2"' in julio.cells[1]._tc.xml   # amarillo = mes faltante
    agosto = next(f for f in tabla.rows if f.cells[0].text == "Ago")
    assert 'FFF1C2' not in agosto.cells[1]._tc.xml


def test_informe_completo_sin_faltantes_no_avisa(con, datos, tmp_path):
    doc = Document(str(informe_financiero.generar(con, 2026, 8, tmp_path / "c.docx", tipo="CUENTAS_COBRAR")))
    assert "Información incompleta" not in _texto(doc)


# --- gráficas ------------------------------------------------------------------------
def _titulo(fig):
    return fig.axes[0].get_title(loc="left")


def test_graficas_con_datos(con, datos):
    for clave, _ in graficas.TIPOS:
        fig = graficas.construir(con, clave, 2026, 8)
        assert "2026" in _titulo(fig)
        assert graficas.a_png(fig).read(8) == b"\x89PNG\r\n\x1a\n"


def test_gráfica_por_turno_respeta_el_orden_y_junta_los_demás():
    datos = {"Suc 1": {"Vespertino": 100, "Matutino": 200, "Nocturno": 50, "Fin de semana": 10, "Extra": 5}}
    fig = graficas.ventas_turno(datos, 2026, 8)
    leyenda = [t.get_text() for t in fig.axes[0].get_legend().get_texts()]
    assert leyenda == ["Matutino", "Vespertino", "Nocturno", "Otros turnos"]
    otros = fig.axes[0].containers[-1]
    assert otros.patches[0].get_height() == pytest.approx(0.15)  # (10 + 5) centavos en pesos


def test_gráfica_de_ganancia_marca_meses_sin_dato(con, datos):
    utilidad = reportes.utilidad_por_mes(con, 2026, 8)
    assert utilidad[:6] == [None] * 6
    assert utilidad[7] == (1_400_000 - 850_000) + (500_000 - 300_000)
    fig = graficas.ganancia_neta(utilidad, 2026)
    etiquetas = [t.get_text() for t in fig.axes[0].texts]
    assert etiquetas.count("s/d") == 6


def test_gráfica_de_una_sucursal(con, datos):
    por_turno = reportes.ventas_por_turno(con, 2026, 8, datos["s1"])
    assert por_turno == {"Suc 1": {"Matutino": 1_000_000, "Vespertino": 400_000}}
    fig = graficas.construir(con, "ganancia_neta", 2026, 8, datos["s2"], "Suc 2")
    assert _titulo(fig) == "Ganancia neta 2026 de Suc 2"


def test_gráfica_sin_datos(con):
    fig = graficas.construir(con, "ventas_sucursal", 2026, 8)
    assert "Sin datos" in fig.axes[0].texts[0].get_text()


def test_historial_del_mas_reciente_al_mas_antiguo(con, datos, tmp_path):
    informe_financiero.generar(con, 2026, 7, tmp_path / "a.docx", tipo="SUELDOS")
    informe_financiero.generar(con, 2026, 8, tmp_path / "b.docx", tipo="SUELDOS")
    assert [f["ruta_archivo"] for f in reportes.historial(con)] == [str(tmp_path / "b.docx"),
                                                                    str(tmp_path / "a.docx")]


def test_cada_tabla_resalta_solo_lo_que_le_falta(con, datos, tmp_path):
    """En julio faltan costo y gastos de Suc 2, pero sus ventas están: la tabla de ventas no se resalta."""
    doc = Document(str(informe_financiero.generar(con, 2026, 8, tmp_path / "i.docx", tipo="INFORME_INGRESOS")))
    assert "Información incompleta" not in _texto(doc)
    doc = Document(str(informe_financiero.generar(con, 2026, 8, tmp_path / "f.docx")))
    # tablas: estado de resultados, ventas del mes, ventas acumuladas, cuentas por cobrar (vacía = nota),
    # gasto global, gasto por sucursal
    acumuladas, gasto_sucursal = doc.tables[2], doc.tables[4]
    assert acumuladas.rows[0].cells[7].text == gasto_sucursal.rows[0].cells[7].text == "Jul"
    assert "FFF1C2" not in acumuladas._tbl.xml
    assert 'w:fill="FFF1C2"' in gasto_sucursal.rows[0].cells[7]._tc.xml
