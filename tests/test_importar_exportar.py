"""RF-32 y RF-33: flujo de importación (analizar → importar) y exportación con plantilla."""
from datetime import date, datetime

import openpyxl
import pytest

from control_interno.importacion import excel_cortes, proceso
from control_interno.importacion.comun import HOJA_INSTRUCCIONES
from control_interno.informes.exportar_excel import exportar_cortes, plantilla_cortes
from control_interno.repos import empresa, mapeos, sucursales, turnos


def _libro(tmp_path, filas, encabezados=None, nombre="cortes.xlsx"):
    """Libro con el formato actual: Suc 2 Matutino con efectivo, tarjeta y salidas."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "08"
    encabezados = encabezados or ["Agosto 2026.", "Suc 2 Matutino", "Efectivo Retirado",
                                  "Tarjeta Sant", "Salidas, Gastos o Caducados "]
    for col, valor in enumerate(encabezados, start=1):
        ws.cell(3, col, valor)
    for fila in filas:
        ws.append(fila)
    ws.append(["Total"])
    ruta = tmp_path / nombre
    wb.save(ruta)
    return ruta


def _cortes(con):
    return con.execute("SELECT COUNT(*) FROM registro_diario").fetchone()[0]


@pytest.fixture
def base(con):
    empresa.guardar(con, "Farmacia")
    s = sucursales.crear(con, "Suc 1")
    turnos.crear(con, s, "Matutino")
    turnos.crear(con, s, "Vespertino")
    return con


def _capturar(con, fecha="2026-08-01", ventas=100000, efectivo=90000, tarjeta=10000):
    t = con.execute("SELECT id_turno, id_sucursal FROM turno WHERE nombre_turno='Matutino'").fetchone()
    con.execute("INSERT INTO registro_diario (id_sucursal, id_turno, fecha, total_ventas, total_efectivo, "
                "total_tarjeta) VALUES (?, ?, ?, ?, ?, ?)",
                (t["id_sucursal"], t["id_turno"], fecha, ventas, efectivo, tarjeta))


# --- RF-32: plantilla oficial -------------------------------------------------

def test_exportar_lleva_instrucciones_y_version(base, tmp_path):
    _capturar(base)
    ruta = exportar_cortes(base, 2026, [8], tmp_path / "x.xlsx")
    libro = openpyxl.load_workbook(ruta)
    assert libro.sheetnames == ["08", HOJA_INSTRUCCIONES]
    assert libro[HOJA_INSTRUCCIONES]["A2"].value == "Versión de plantilla"


def test_plantilla_vacia_se_reconoce_sin_filas(base, tmp_path):
    _capturar(base)  # la plantilla no debe traer datos
    ruta = plantilla_cortes(base, 2026, 9, tmp_path / "plantilla.xlsx")
    a = proceso.analizar(base, ruta)
    assert (a.tipo, a.es_plantilla, a.validos, a.rechazado) == (proceso.CORTES, True, 0, False)
    hoja = openpyxl.load_workbook(ruta)["09"]
    assert hoja["B3"].value == "Suc 1 Matutino"
    assert hoja["B4"].value is None


def test_plantilla_llena_se_importa_con_origen_importacion(base, tmp_path):
    ruta = plantilla_cortes(base, 2026, 8, tmp_path / "p.xlsx")
    libro = openpyxl.load_workbook(ruta)
    libro["08"]["B4"] = 1500.50   # venta Suc 1 Matutino del 1 de agosto
    libro["08"]["C4"] = 1500.50   # efectivo
    libro.save(ruta)
    a = proceso.analizar(base, ruta)
    resumen = proceso.importar(base, [a], reemplazar=False)
    assert resumen.nuevos == 1
    fila = base.execute("SELECT origen, total_ventas, diferencia_corte FROM registro_diario").fetchone()
    assert tuple(fila) == ("IMPORTACION", 150050, 0)


def test_plantilla_con_error_se_rechaza_completa(base, tmp_path):
    ruta = plantilla_cortes(base, 2026, 8, tmp_path / "p.xlsx")
    libro = openpyxl.load_workbook(ruta)
    libro["08"]["B4"] = 100      # fila buena
    libro["08"]["A14"] = "31/02/2026"  # fecha imposible en la fila 14
    libro["08"]["B14"] = 200
    libro.save(ruta)
    a = proceso.analizar(base, ruta)
    assert a.rechazado
    assert a.problema == ("Error de importación en la fila 14 (hoja 08): formato de fecha no válido. "
                          "No se modificó ningún registro.")
    resumen = proceso.importar(base, [a], reemplazar=True)
    assert resumen.rechazados == ["p.xlsx"]
    assert _cortes(base) == 0


def test_plantilla_de_otra_version_se_rechaza(base, tmp_path):
    ruta = plantilla_cortes(base, 2026, 8, tmp_path / "p.xlsx")
    libro = openpyxl.load_workbook(ruta)
    libro[HOJA_INSTRUCCIONES]["B2"] = "0"
    libro.save(ruta)
    a = proceso.analizar(base, ruta)
    assert a.rechazado and "versión de la plantilla" in a.problema


# --- RF-33: libros actuales ---------------------------------------------------

def test_libro_actual_importa_validas_y_lista_errores(base, tmp_path):
    ruta = _libro(tmp_path, [
        [datetime(2026, 8, 1), 1000, 900, 100, None],
        [datetime(2026, 8, 2), 1000, -5, 100, None],     # efectivo negativo
        ["no es fecha", 1000, 1000, None, None],          # fecha mala
        [datetime(2026, 8, 4), "abc", 1000, None, None],  # venta no numérica
        [datetime(2026, 8, 5), 2000, 1500, 500, -20],     # salidas negativas sí se aceptan
    ])
    a = proceso.analizar(base, ruta)
    assert (a.tipo, a.es_plantilla, a.rechazado, a.validos) == (proceso.CORTES, False, False, 2)
    assert [(e.fila, e.mensaje) for e in a.errores] == [
        (5, "El efectivo no puede ser negativo."),
        (6, "Formato de fecha no válido."),
        (7, "Importe no válido: 'abc'"),
    ]
    resumen = proceso.importar(base, [a], reemplazar=False)
    assert (resumen.nuevos, resumen.con_error) == (2, 3)
    assert base.execute("SELECT DISTINCT origen FROM registro_diario").fetchone()[0] == "MIGRACION"

    salida = proceso.exportar_errores([a], tmp_path / "errores.xlsx")
    hoja = openpyxl.load_workbook(salida).active
    assert [c.value for c in hoja[1]] == ["Archivo", "Hoja", "Fila", "Sucursal", "Turno", "Error"]
    assert hoja.max_row == 4
    assert hoja["C2"].value == 5 and hoja["D2"].value == "Suc 2"


def test_cortes_existentes_se_omiten_o_reemplazan(base, tmp_path):
    _capturar(base, "2026-08-01")
    ruta = _libro(tmp_path, [[datetime(2026, 8, 1), 500, 500, None, None],
                             [datetime(2026, 8, 2), 700, 700, None, None]],
                  encabezados=["Agosto 2026.", "Suc 1 Matutino", "Efectivo Retirado",
                               "Tarjeta Sant", "Salidas, Gastos o Caducados "])
    a = proceso.analizar(base, ruta)
    assert a.existentes == 1

    r = proceso.importar(base, [a], reemplazar=False)
    assert (r.nuevos, r.omitidos, r.reemplazados) == (1, 1, 0)
    assert base.execute("SELECT total_ventas FROM registro_diario WHERE fecha='2026-08-01'").fetchone()[0] == 100000

    r = proceso.importar(base, [proceso.analizar(base, ruta)], reemplazar=True)
    assert (r.nuevos, r.omitidos, r.reemplazados) == (0, 0, 2)
    assert base.execute("SELECT total_ventas FROM registro_diario WHERE fecha='2026-08-01'").fetchone()[0] == 50000


def test_columna_no_reconocida_y_mapeo_guardado(base, tmp_path):
    encabezados = ["Agosto 2026.", "Suc 2 Matutino", "Efvo. en caja", "Tarjeta Sant"]
    ruta = _libro(tmp_path, [[datetime(2026, 8, 1), 1000, 900, 100]], encabezados=encabezados)
    a = proceso.analizar(base, ruta, mapeos.obtener(base))
    assert a.cortes.no_reconocidas == ["Efvo. en caja"]
    # sin mapeo, el bloque se corta: no hay efectivo y la tarjeta queda fuera
    assert a.cortes.cortes[0].efectivo == 0

    mapeo = mapeos.guardar(base, {"Efvo. en caja": "efectivo"})
    assert mapeos.obtener(base) == {"efvo. en caja": "efectivo"}
    a = proceso.analizar(base, ruta, mapeo)
    assert a.cortes.no_reconocidas == []
    c = a.cortes.cortes[0]
    assert (c.efectivo, c.tarjeta, c.diferencia) == (90000, 10000, 0)


def test_ignorar_columna_mantiene_el_bloque(base, tmp_path):
    encabezados = ["Agosto 2026.", "Suc 2 Matutino", "Folio", "Efectivo Retirado"]
    ruta = _libro(tmp_path, [[datetime(2026, 8, 1), 1000, "A-1", 1000]], encabezados=encabezados)
    mapeo = mapeos.guardar(base, {"Folio": excel_cortes.IGNORAR})
    a = proceso.analizar(base, ruta, mapeo)
    assert a.cortes.no_reconocidas == []
    assert a.cortes.cortes[0].efectivo == 100000


def test_archivo_que_no_es_excel(base, tmp_path):
    ruta = tmp_path / "notas.xlsx"
    ruta.write_text("hola")
    a = proceso.analizar(base, ruta)
    assert a.rechazado and a.problema.startswith("No se pudo abrir el archivo")


def test_formato_desconocido(base, tmp_path):
    wb = openpyxl.Workbook()
    wb.active["A1"] = "Lista de precios"
    ruta = tmp_path / "otro.xlsx"
    wb.save(ruta)
    a = proceso.analizar(base, ruta)
    assert (a.tipo, a.problema) == (proceso.DESCONOCIDO, proceso.MSG_FORMATO)


def test_concentrado_se_reconoce(base, tmp_path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws["A1"] = "Farmacia 2026"
    ws["A2"] = "Ventas por turno Ejercicio 2026"
    ws.append(["Sucursal", "Ene", "Feb"])
    ws.append(["Suc 1 Mat", 10, 20])
    ws.append(["Total"])
    ruta = tmp_path / "concentrado.xlsx"
    wb.save(ruta)
    a = proceso.analizar(base, ruta)
    assert (a.tipo, a.validos) == (proceso.CONCENTRADO, 2)
    assert proceso.importar(base, [a], reemplazar=True).mensuales == 2


def test_importacion_es_todo_o_nada(base, tmp_path):
    """Si algo falla al guardar, no queda nada de ningún archivo (ROLLBACK)."""
    bueno = proceso.analizar(base, _libro(tmp_path, [[datetime(2026, 8, 1), 10, 10, None, None]]))
    malo = proceso.Archivo(tmp_path / "malo.xlsx", proceso.CORTES, excel_cortes.Resultado(cortes=[
        excel_cortes.CorteLeido("08", 4, date(2026, 8, 1), "Suc 9", None, "Matutino", ventas=-1)]))
    with pytest.raises(Exception):
        proceso.importar(base, [bueno, malo], reemplazar=True)
    assert _cortes(base) == 0
    assert base.execute("SELECT COUNT(*) FROM sucursal WHERE nombre='Suc 9'").fetchone()[0] == 0
