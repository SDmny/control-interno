"""Bloque E, lógica: concentrado anual (RF-20 a RF-23) y estado de resultados (RF-22, RF-28, RF-29)."""
from datetime import date

import pytest

from control_interno.informes import informe_financiero
from control_interno.repos import concentrado, reportes, resultados
from control_interno.repos.resultados import DatosMes

from .datos_bloque_d import cargar

HOY = date(2026, 12, 20)


@pytest.fixture
def b(con):
    return cargar(con, 2026, 12)


def _fila(matriz, nombre):
    return next(f for f in matriz.filas if f.etiqueta == nombre)


# --- RF-20 ---------------------------------------------------------------------
def test_ventas_totales_empresa_por_sucursal_y_mes(con, b):
    m = concentrado.ventas_totales(con, 2026)
    suc1 = _fila(m, "Suc 1")
    assert suc1.valores[10] == 100000                      # noviembre
    assert suc1.valores[11] == 200000 + 80000 + 120000     # diciembre
    assert suc1.total == 100000 + 400000
    assert m.total.es_total and m.total.valores[11] == 400000 + 100000
    assert m.total.total == sum(f.total for f in m.filas[:-1])


def test_ventas_totales_sucursal_desglosa_por_turno(con, b):
    m = concentrado.ventas_totales(con, 2026, b["s1"])
    assert [f.etiqueta for f in m.filas] == ["Matutino", "Vespertino", "Total"]
    assert _fila(m, "Matutino").valores[11] == 320000
    assert _fila(m, "Vespertino").valores[11] == 80000


def test_anio_sin_operaciones_muestra_doce_meses_en_cero(con, b):
    m = concentrado.ventas_totales(con, 2024)
    assert all(f.valores == [0] * 12 for f in m.filas)
    assert m.total.total == 0
    assert len(m.total.valores) == 12


def test_mes_historico_se_usa_si_no_hay_cortes(con, b):
    con.execute("INSERT INTO venta_mensual_historica (anio, mes, id_sucursal, id_turno, total_ventas) "
                "VALUES (2026, 3, ?, NULL, 777700)", (b["s1"],))
    m = concentrado.ventas_totales(con, 2026)
    assert _fila(m, "Suc 1").valores[2] == 777700


# --- RF-22 ---------------------------------------------------------------------
def test_guardar_gasto_recalcula_ventas_netas(con, b):
    assert _fila(concentrado.ventas_netas(con, 2026), "Suc 1").valores[11] is None  # sin captura
    resultados.guardar_gasto(con, 2026, 12, b["s1"], 50000, hoy=HOY)
    m = concentrado.ventas_netas(con, 2026)
    assert _fila(m, "Suc 1").valores[11] == 400000 - 50000
    assert _fila(concentrado.gastos(con, 2026), "Suc 1").valores[11] == 50000


def test_gasto_conserva_costo_y_cifras_manuales(con, b):
    resultados.guardar_mes(con, 2026, 12, [DatosMes(b["s1"], costo=10000, gastos=1000,
                                                    ventas_manual=500000)], hoy=HOY)
    resultados.guardar_gasto(con, 2026, 12, b["s1"], 2000, hoy=HOY)
    r = _fila_estado(con, b["s1"])
    assert (r["costo"], r["gastos"], r["ventas"], r["ventas_manual"]) == (10000, 2000, 500000, True)


@pytest.mark.parametrize("monto", [-1, 1.5, "10"])
def test_gasto_invalido(con, b, monto):
    with pytest.raises(ValueError, match="importe válido"):
        resultados.guardar_gasto(con, 2026, 12, b["s1"], monto, hoy=HOY)


def test_gasto_de_mes_anterior_queda_en_bitacora(con, b):
    resultados.guardar_gasto(con, 2026, 11, b["s1"], 3000, hoy=HOY)
    resultados.guardar_gasto(con, 2026, 12, b["s1"], 3000, hoy=HOY)  # mes en curso: sin bitácora
    acciones = [f["accion"] for f in con.execute("SELECT accion FROM bitacora")]
    assert acciones.count("EDITAR_GASTOS_MES_ANTERIOR") == 1


def test_mes_cerrado_no_se_modifica(con, b):
    con.execute("UPDATE registro_diario SET archivado = 1 WHERE fecha LIKE '2026-11-%'")
    assert resultados.mes_cerrado(con, 2026, 11) and not resultados.mes_cerrado(con, 2026, 12)
    with pytest.raises(ValueError, match="ejercicio cerrado"):
        resultados.guardar_gasto(con, 2026, 11, b["s1"], 100, hoy=HOY)


# --- RF-21 ---------------------------------------------------------------------
def test_ventas_netas_porcentaje_sucursal_sobre_sus_ventas(con, b):
    resultados.guardar_gasto(con, 2026, 12, b["s1"], 100000, hoy=HOY)
    m = concentrado.ventas_netas(con, 2026, b["s1"], porcentaje=True)
    assert m.filas[0].valores[11] == 75.0  # (400000-100000)/400000
    assert m.filas[0].valores[0] == 0.0    # enero sin ventas: sin error


def test_ventas_netas_porcentaje_empresa_es_aporte_al_neto(con, b):
    resultados.guardar_gasto(con, 2026, 12, b["s1"], 100000, hoy=HOY)  # neta s1 = 300000
    resultados.guardar_gasto(con, 2026, 12, b["s2"], 0, hoy=HOY)       # neta s2 = 100000
    m = concentrado.ventas_netas(con, 2026, porcentaje=True)
    assert _fila(m, "Suc 1").valores[11] == 75.0
    assert _fila(m, "Suc 2").valores[11] == 25.0
    assert m.total.valores[11] == 100.0 and m.total.valores[0] == 0.0


def test_pct_sin_divisor():
    assert concentrado.pct(500, 0) == 0.0 and concentrado.pct(None, 100) == 0.0


# --- RF-28 / RF-29 -------------------------------------------------------------
def _fila_estado(con, id_sucursal):
    return next(r for r in resultados.estado_del_mes(con, 2026, 12) if r["id_sucursal"] == id_sucursal)


def test_estado_del_mes_lista_todas_las_sucursales(con, b):
    filas = resultados.estado_del_mes(con, 2026, 12)
    assert [f["sucursal"] for f in filas] == ["Suc 1", "Suc 2"]
    assert filas[0]["ventas"] == 400000 and filas[0]["utilidad"] is None


def test_guardar_mes_calcula_utilidad_y_confirma(con, b):
    resultados.guardar_mes(con, 2026, 12, [DatosMes(b["s1"], costo=150000, gastos=50000),
                                           DatosMes(b["s2"], costo=40000, gastos=10000)], hoy=HOY)
    r = _fila_estado(con, b["s1"])
    assert r["utilidad"] == 400000 - 150000 - 50000 and r["confirmado"]
    assert not r["ventas_manual"] and not r["utilidad_manual"]


def test_cifras_manuales_se_marcan_y_alimentan_el_resto(con, b):
    resultados.guardar_mes(con, 2026, 12, [DatosMes(b["s1"], costo=0, gastos=0, ventas_manual=450000),
                                           DatosMes(b["s2"], costo=0, gastos=0, utilidad_manual=12345)],
                           hoy=HOY)
    s1, s2 = _fila_estado(con, b["s1"]), _fila_estado(con, b["s2"])
    assert s1["ventas"] == 450000 and s1["ventas_manual"] and s1["ventas_calculadas"] == 400000
    assert s1["utilidad"] == 450000
    assert s2["utilidad"] == 12345 and s2["utilidad_manual"] and not s2["ventas_manual"]
    assert _fila(concentrado.ventas_totales(con, 2026), "Suc 1").valores[11] == 400000  # cortes, no la cifra manual


def test_restaurar_cifra_calculada(con, b):
    resultados.guardar_mes(con, 2026, 12, [DatosMes(b["s1"], ventas_manual=1)], hoy=HOY)
    resultados.guardar_mes(con, 2026, 12, [DatosMes(b["s1"], ventas_manual=None)], hoy=HOY)
    assert not _fila_estado(con, b["s1"])["ventas_manual"]


def test_guardar_mes_valida_y_es_atomico(con, b):
    with pytest.raises(ValueError, match="importe válido"):
        resultados.guardar_mes(con, 2026, 12, [DatosMes(b["s1"], costo=100), DatosMes(b["s2"], gastos=-5)],
                               hoy=HOY)
    assert con.execute("SELECT COUNT(*) FROM resultado_mensual").fetchone()[0] == 0


def test_mes_anterior_en_resultados_va_a_bitacora(con, b):
    resultados.guardar_mes(con, 2026, 11, [DatosMes(b["s1"], gastos=1)], hoy=HOY)
    assert con.execute("SELECT COUNT(*) FROM bitacora WHERE accion = 'EDITAR_RESULTADOS_MES_ANTERIOR'"
                       ).fetchone()[0] == 1


def test_informe_usa_cifras_manuales_y_genera_documento(con, b, tmp_path):
    from docx import Document
    resultados.guardar_mes(con, 2026, 12, [DatosMes(b["s1"], costo=100000, gastos=50000, ventas_manual=450000),
                                           DatosMes(b["s2"], costo=0, gastos=0)], hoy=HOY)
    ruta = informe_financiero.generar_estado_resultados(con, 2026, 12, tmp_path / "er.docx")
    doc = Document(str(ruta))
    texto = "\n".join(c.text for t in doc.tables for r in t.rows for c in r.cells)
    assert "$ 4,500.00" in texto and "$ 3,000.00" in texto  # ventas y utilidad de Suc 1
    assert "manualmente" in "\n".join(p.text for p in doc.paragraphs)
    assert con.execute("SELECT COUNT(*) FROM estado_resultados").fetchone()[0] == 1
    assert con.execute("SELECT tipo FROM reportes_generados").fetchone()[0] == "ESTADO_RESULTADOS"


def test_reportes_resultados_mes_incluye_sucursal_sin_ventas(con, b):
    from control_interno.repos import sucursales
    s3 = sucursales.crear(con, "Suc 3")
    resultados.guardar_gasto(con, 2026, 12, s3, 5000, hoy=HOY)
    nombres = [r["sucursal"] for r in reportes.resultados_mes(con, 2026, 12)]
    assert "Suc 3" in nombres
