import openpyxl

from control_interno.importacion import excel_cortes
from control_interno.informes.exportar_excel import exportar_cortes
from control_interno.repos import empresa, sucursales


def test_exportar_y_volver_a_importar(con, tmp_path):
    empresa.guardar(con, "Prueba")
    s1 = sucursales.crear(con, "Suc 1")
    con.execute("UPDATE sucursal SET clave = '100' WHERE id_sucursal = ?", (s1,))
    mat = con.execute("INSERT INTO turno (id_sucursal, nombre_turno) VALUES (?, 'Matutino')", (s1,)).lastrowid
    con.execute("INSERT INTO turno (id_sucursal, nombre_turno) VALUES (?, 'Vespertino')", (s1,))
    con.execute(
        "INSERT INTO registro_diario (id_sucursal, id_turno, fecha, total_ventas, total_efectivo, "
        "total_tarjeta, vale_diferencia, salida_adicional) VALUES (?, ?, '2026-08-01', 867850, 827400, 0, 0, 42000)",
        (s1, mat))
    ruta = exportar_cortes(con, 2026, [8, 9], tmp_path / "cortes.xlsx")

    hoja = openpyxl.load_workbook(ruta)["08"]
    assert hoja["B3"].value == "100 Suc 1 Matutino"
    assert hoja["G4"].value == "=-B4+C4+D4+E4+F4"
    assert hoja.cell(35, 1).value == "Total"  # 31 días + 3 filas de encabezado + 1

    res = excel_cortes.leer(ruta)
    assert len(res.cortes) == 1
    c = res.cortes[0]
    assert (c.sucursal, c.clave, c.turno, c.ventas, c.salidas, c.diferencia) == (
        "Suc 1", "100", "Matutino", 867850, 42000, 1550)
