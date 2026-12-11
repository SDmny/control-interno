from datetime import date

import pytest

from control_interno.repos import empresa, reportes, sucursales
from control_interno.servicios.periodos import quincenas
from control_interno.servicios.resultados import porcentaje, utilidad_neta


@pytest.fixture
def datos(con):
    empresa.guardar(con, "Prueba")
    s1 = sucursales.crear(con, "Suc 1")
    cd = con.execute("INSERT INTO sucursal (nombre, tipo) VALUES ('CD', 'CENTRO_DISTRIBUCION')").lastrowid
    t_mat = con.execute("INSERT INTO turno (id_sucursal, nombre_turno) VALUES (?, 'Matutino')", (s1,)).lastrowid
    t_cd = con.execute("INSERT INTO turno (id_sucursal, nombre_turno) VALUES (?, 'Matutino')", (cd,)).lastrowid
    ana = con.execute("INSERT INTO cajero (id_sucursal, nombre) VALUES (?, 'Ana')", (s1,)).lastrowid
    filas = [
        # sucursal, turno, fecha, cajero, ventas, efectivo, tarjeta, salidas
        (s1, t_mat, "2026-08-01", ana, 10000, 9000, 900, 0),    # -100
        (s1, t_mat, "2026-08-02", None, 5000, 4000, 500, 600),  # +100
        (s1, t_mat, "2026-08-20", ana, 8000, 7000, 950, 0),     # -50
        (cd, t_cd, "2026-08-01", None, 50000, 0, 1000, 0),      # CD: no cuenta
    ]
    for f in filas:
        con.execute(
            "INSERT INTO registro_diario (id_sucursal, id_turno, fecha, id_cajero, total_ventas, "
            "total_efectivo, total_tarjeta, salida_adicional) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", f)
    return con


def test_quincenas():
    assert quincenas(2026, 2) == [(date(2026, 2, 1), date(2026, 2, 15)),
                                  (date(2026, 2, 16), date(2026, 2, 28))]
    assert quincenas(2026, 8, corte=10)[1][0] == date(2026, 8, 11)
    with pytest.raises(ValueError):
        quincenas(2026, 8, corte=31)


def test_faltantes_por_cajero(datos):
    q1, _ = quincenas(2026, 8)
    filas = {f["grupo"]: dict(f) for f in reportes.faltantes_por(datos, *q1, agrupar="cajero")}
    assert filas["Ana"]["faltante"] == -100
    assert filas["Sin cajero"]["sobrante"] == 100
    mes = reportes.faltantes_por(datos, date(2026, 8, 1), date(2026, 8, 31), agrupar="sucursal")
    assert [(f["grupo"], f["cortes"], f["neto"]) for f in mes] == [("Suc 1", 3, -50)]


def test_total_a_depositar(datos):
    t = reportes.total_a_depositar(datos, date(2026, 8, 1), date(2026, 8, 31))
    assert t["ventas"] == 23000  # sin el CD
    assert t["a_depositar"] == 23000 - 2350 - 600


def test_utilidad():
    assert utilidad_neta(100000, 60000, 25000) == 15000
    assert porcentaje(15000, 100000) == 15.0
    assert porcentaje(1, 0) is None
