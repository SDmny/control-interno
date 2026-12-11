from docx import Document

from control_interno.informes import informe_financiero
from control_interno.informes.secciones import SECCIONES
from control_interno.repos import datos_reporte, empresa, sucursales


def _datos(con):
    empresa.guardar(con, "Farmacia Prueba")
    s1 = sucursales.crear(con, "Suc 1")
    t = con.execute("INSERT INTO turno (id_sucursal, nombre_turno) VALUES (?, 'Matutino')", (s1,)).lastrowid
    con.execute("INSERT INTO registro_diario (id_sucursal, id_turno, fecha, total_ventas, total_efectivo) "
                "VALUES (?, ?, '2026-08-03', 1000000, 1000000)", (s1, t))
    con.execute("INSERT INTO resultado_mensual (anio, mes, id_sucursal, costo_mercancia, gastos_operacion) "
                "VALUES (2026, 8, ?, 600000, 250000)", (s1,))
    datos_reporte.reemplazar(con, "2026-08", "cuentas_cobrar", [("Cliente A", 150000, "30 días")])


def _texto(doc):
    partes = [p.text for p in doc.paragraphs]
    for tabla in doc.tables:
        for fila in tabla.rows:
            partes += [c.text for c in fila.cells]
    return "\n".join(partes)


def test_informe_sin_plantilla(con, tmp_path):
    _datos(con)
    ruta = informe_financiero.generar(con, 2026, 8, tmp_path / "informe.docx")
    texto = _texto(Document(str(ruta)))
    assert "AGOSTO 2026" in texto
    for s in SECCIONES:
        assert s.titulo in texto
    assert "$ 1,500.00" in texto        # utilidad 10,000 - 6,000 - 2,500
    assert "15.00 %" in texto
    assert "Cliente A" in texto and "30 días" in texto
    assert con.execute("SELECT COUNT(*) FROM reportes_generados").fetchone()[0] == 1


def test_informe_con_plantilla(con, tmp_path):
    _datos(con)
    plantilla = Document()
    p = plantilla.add_paragraph()
    p.add_run("Empresa 2025 ")
    p.add_run("AGOST")
    p.add_run("O 2025")   # Word suele partir el texto así
    plantilla.save(str(tmp_path / "plantilla.docx"))
    ruta = informe_financiero.generar(con, 2026, 9, tmp_path / "sep.docx", tmp_path / "plantilla.docx")
    primero = Document(str(ruta)).paragraphs[0].text
    assert primero == "Farmacia Prueba 2026 SEPTIEMBRE 2026"
