"""Bloque D: Corte del mes (RF-15 a RF-18) sin pantalla."""
from datetime import date

import pytest

from control_interno.informes import exportar_excel
from control_interno.repos import corte_mes, cortes
from control_interno.repos.corte_mes import Filtro

from .datos_bloque_d import HOY, cargar


@pytest.fixture
def b(con):
    return cargar(con)


DIC = (date(2026, 12, 1), date(2026, 12, 31))


def test_filtro_inicial_empresa_es_el_ultimo_dia_de_todas(con, b):
    f = corte_mes.filtro_inicial(con, None, hoy=HOY)
    assert (f.desde, f.hasta, f.id_sucursal) == (date(2026, 12, 12), date(2026, 12, 12), None)
    filas = corte_mes.consultar(con, f)
    assert [r["etiqueta"] for r in filas] == ["Suc 1 Matutino", "Suc 2 Matutino", "Suc 2 Vespertino"]


def test_filtro_inicial_sucursal_es_su_mes_completo(con, b):
    f = corte_mes.filtro_inicial(con, b["s2"], hoy=HOY)
    assert (f.desde, f.hasta, f.id_sucursal) == (*DIC, b["s2"])
    assert len(corte_mes.consultar(con, f)) == 2


def test_sin_cortes_usa_hoy_y_no_hay_filas(con):
    f = corte_mes.filtro_inicial(con, None, hoy=HOY)
    assert (f.desde, f.hasta) == (HOY, HOY)
    assert corte_mes.consultar(con, f) == []
    assert corte_mes.totales(con, f)["total_ventas"] == 0
    assert corte_mes.MSG_SIN_DATOS == "No existen registros diarios cargados para el periodo seleccionado."


def test_rango_ilogico(con, b):
    with pytest.raises(ValueError, match="^Rango de fechas inválido.$"):
        corte_mes.consultar(con, Filtro(date(2026, 12, 12), date(2026, 12, 1)))


def test_detalle_trae_columnas_del_rf18_y_mas_reciente_primero(con, b):
    filas = corte_mes.consultar(con, Filtro(*DIC, b["s1"]))
    assert [r["fecha"] for r in filas] == ["2026-12-12", "2026-12-11", "2026-12-11"]
    r = filas[0]
    assert (r["total_efectivo"], r["total_tarjeta"], r["total_ventas"], r["salida_adicional"],
            r["diferencia_corte"], r["cajero"]) == (100000, 20000, 120000, 1000, 1000, "Ana López")
    assert r["id_registro"] == b["ids"]["d3"]


def test_totales_por_columna(con, b):
    t = corte_mes.totales(con, Filtro(*DIC))
    assert t["cortes"] == 5
    assert t["total_ventas"] == 200000 + 80000 + 120000 + 60000 + 40000
    assert t["diferencia_corte"] == 0 - 500 + 1000 - 500 - 50


def test_filtro_por_turno_en_modo_sucursal(con, b):
    filas = corte_mes.consultar(con, Filtro(*DIC, b["s1"], id_turno=b["turnos"]["s1v"]))
    assert [r["id_registro"] for r in filas] == [b["ids"]["d2"]]


@pytest.mark.parametrize("desglose, esperado", [
    ("dia", [("2026-12-12", None, 3, 220000), ("2026-12-11", None, 2, 280000)]),
    ("sucursal", [(None, "Suc 1", 3, 400000), (None, "Suc 2", 2, 100000)]),
])
def test_desgloses_de_empresa(con, b, desglose, esperado):
    filas = corte_mes.consultar(con, Filtro(*DIC, desglose=desglose))
    assert [(r["fecha"], r["etiqueta"], r["cortes"], r["total_ventas"]) for r in filas] == esperado
    assert all(r["id_registro"] is None for r in filas)


def test_desglose_por_turno_en_sucursal(con, b):
    filas = corte_mes.consultar(con, Filtro(*DIC, b["s1"], desglose="turno"))
    assert [(r["etiqueta"], r["cortes"]) for r in filas] == [("Suc 1 Matutino", 2), ("Suc 1 Vespertino", 1)]


def test_desglose_no_valido(con, b):
    with pytest.raises(ValueError):
        corte_mes.consultar(con, Filtro(*DIC, desglose="año; DROP TABLE x"))


def test_eliminar_corte_quita_su_incidencia_y_deja_bitacora(con, b):
    id_reg = b["ids"]["d2"]
    assert con.execute("SELECT COUNT(*) FROM faltantes_caja WHERE id_registro = ?", (id_reg,)).fetchone()[0]
    cortes.eliminar(con, id_reg)
    assert cortes.obtener(con, id_reg) is None
    assert not con.execute("SELECT COUNT(*) FROM faltantes_caja WHERE id_registro = ?", (id_reg,)).fetchone()[0]
    accion, detalles = con.execute("SELECT accion, detalles FROM bitacora").fetchone()
    assert accion == "ELIMINAR_CORTE"
    assert "Suc 1 2026-12-11 Vespertino" in detalles and "POR_ATENDER" in detalles


def test_no_se_elimina_un_corte_archivado(con, b):
    id_reg = b["ids"]["n1"]
    con.execute("UPDATE registro_diario SET archivado = 1 WHERE id_registro = ?", (id_reg,))
    with pytest.raises(ValueError, match="ejercicio cerrado"):
        cortes.eliminar(con, id_reg)
    assert cortes.obtener(con, id_reg) is not None


def test_exportar_vista(tmp_path, con, b):
    import openpyxl
    f = Filtro(*DIC, b["s1"])
    filas = corte_mes.consultar(con, f)
    t = corte_mes.totales(con, f)
    ruta = exportar_excel.exportar_vista(
        "Farmacia", "Corte del mes", ["Fecha", "Sucursal / Turno", "Venta total"],
        [[date.fromisoformat(r["fecha"]), r["etiqueta"], r["total_ventas"]] for r in filas],
        tmp_path / "vista.xlsx", totales=["Total", "", t["total_ventas"]], importes={2})
    hoja = openpyxl.load_workbook(ruta).active
    assert [c.value for c in hoja[4]] == ["Fecha", "Sucursal / Turno", "Venta total"]
    assert hoja["C5"].value == 1200.0
    assert hoja["C8"].value == 4000.0 and hoja["A8"].value == "Total"
    assert hoja["C5"].number_format == exportar_excel.FORMATO
