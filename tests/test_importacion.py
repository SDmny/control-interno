"""Pruebas con libros chiquitos que imitan el formato real (no se suben los archivos reales)."""
from datetime import datetime

import openpyxl
import pytest

from control_interno.importacion import excel_concentrado, excel_cortes, guardar
from control_interno.repos import empresa


@pytest.fixture
def libro_cortes(tmp_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "08"
    ws["A1"] = "Empresa 2026"
    encabezados = [
        "Agosto 2026.", "100 CD Matutino", "Tarjeta Sant", "Salidas, Gastos o Caducados ",
        None, "=A3",
        "Suc 2 Matutino", "Efectivo Retirado", "Tarjeta Sant", "Vale Dif",
        "Salidas, Gastos o Caducados ", "Diferencia en corte",
        "Total a depositar", "Día",
    ]
    for col, valor in enumerate(encabezados, start=1):
        ws.cell(3, col, valor)
    #            fecha                CD venta, tarjeta, salidas, -, =A4, venta, efvo, tarj, vale, salidas, dif
    ws.append([datetime(2026, 8, 1), 5756.47, None, None, None, None, 3950, 3621, 329, None, None, 0])
    ws.append([datetime(2026, 8, 2), None, None, None, None, None, 6213.1, 5421.5, 792, None, -324, -323.6])
    ws.append([datetime(2026, 8, 3), None, None, None, None, None, None, None, None, None, None, None])
    ws.append(["Total"])
    ruta = tmp_path / "cortes.xlsx"
    wb.save(ruta)
    return ruta


@pytest.fixture
def libro_concentrado(tmp_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws["A1"] = "Empresa 2026"
    ws["A2"] = "Ventas por turno Ejercicio 2026"
    ws.append(["Sucursal", "Ene", "Feb", "Mzo", "Abr", "May", "Jun", "Sucursal", "Jul", "Ago"])
    ws.append(["CD", 100.5, 200, None, None, None, None, "CD", None, 300])
    ws.append(["Suc 1 Mat", 10, 20, None, None, None, None, "Suc 1 Mat", None, 30])
    ws.append(["Total"])
    ws.append([])
    ws.append(["Utilidad neta Acumulada 2026"])
    ws.append(["Sucursal", "Ene", "Feb"])
    ws.append(["Suc 1 Mat", -5.25, 7])
    ws.append(["Total"])
    ruta = tmp_path / "concentrado.xlsx"
    wb.save(ruta)
    return ruta


def test_detecta_bloques(libro_cortes):
    hoja = openpyxl.load_workbook(libro_cortes).active
    bloques = excel_cortes.detectar_bloques(hoja[3])
    assert [(b.sucursal, b.clave, b.turno) for b in bloques] == [
        ("CD", "100", "Matutino"), ("Suc 2", None, "Matutino")]
    assert set(bloques[1].columnas) == {"efectivo", "tarjeta", "vale", "salidas", "diferencia_excel"}


def test_lee_cortes_y_cuadra_con_excel(libro_cortes):
    res = excel_cortes.leer(libro_cortes)
    assert len(res.cortes) == 3  # el 3 de agosto viene vacío
    suc2 = [c for c in res.cortes if c.sucursal == "Suc 2"]
    for c in suc2:
        assert c.diferencia == c.diferencia_excel
    assert suc2[1].salidas == -32400


def test_guardar_cortes(con, libro_cortes):
    empresa.guardar(con, "Prueba")
    res = excel_cortes.leer(libro_cortes)
    assert guardar.guardar_cortes(con, res).nuevos == 3
    conteo = guardar.guardar_cortes(con, res)  # reimportar no duplica: reemplaza
    assert (conteo.nuevos, conteo.reemplazados) == (0, 3)
    conteo = guardar.guardar_cortes(con, res, reemplazar=False)
    assert (conteo.guardados, conteo.omitidos) == (0, 3)
    assert con.execute("SELECT COUNT(*) FROM registro_diario").fetchone()[0] == 3
    cd = con.execute("SELECT clave FROM sucursal WHERE nombre='CD'").fetchone()
    assert cd[0] == "100"
    dif = con.execute(
        "SELECT diferencia_corte FROM registro_diario r JOIN sucursal s USING (id_sucursal) "
        "WHERE s.nombre='Suc 2' AND fecha='2026-08-02'").fetchone()[0]
    assert dif == -32360


def test_guardar_sin_empresa(con, libro_cortes):
    with pytest.raises(ValueError):
        guardar.guardar_cortes(con, excel_cortes.leer(libro_cortes))


def test_concentrado(con, libro_concentrado):
    res = excel_concentrado.leer(libro_concentrado)
    assert {(v.sucursal, v.turno, v.mes, v.ventas) for v in res.ventas} == {
        ("CD", None, 1, 10050), ("CD", None, 2, 20000), ("CD", None, 8, 30000),
        ("Suc 1", "Matutino", 1, 1000), ("Suc 1", "Matutino", 2, 2000), ("Suc 1", "Matutino", 8, 3000),
    }
    assert [(u.sucursal, u.mes, u.utilidad) for u in res.utilidades] == [("Suc 1", 1, -525), ("Suc 1", 2, 700)]
    empresa.guardar(con, "Prueba")
    assert guardar.guardar_concentrado(con, res) == (6, 2)
    assert guardar.guardar_concentrado(con, res) == (6, 2)
    assert con.execute("SELECT COUNT(*) FROM venta_mensual_historica").fetchone()[0] == 6
