"""RF-32: plantilla de catálogos (sucursales, turnos y cajeros), descarga, validación e importación."""
import openpyxl
import pytest

from control_interno.importacion import excel_catalogos, proceso
from control_interno.importacion.comun import HOJA_INSTRUCCIONES
from control_interno.repos import cajeros, empresa, sucursales, turnos


@pytest.fixture
def base(con):
    empresa.guardar(con, "Farmacia")
    cd = sucursales.crear(con, "CD", clave="100")
    turnos.crear(con, cd, "Matutino")
    cajeros.crear(con, "Ana López", cd)
    return con


def _plantilla(con, tmp_path, sucursales_=(), turnos_=(), cajeros_=(), nombre="cat.xlsx"):
    ruta = excel_catalogos.escribir(con, tmp_path / nombre)
    libro = openpyxl.load_workbook(ruta)
    for hoja, filas in ((excel_catalogos.SUCURSALES, sucursales_),
                        (excel_catalogos.TURNOS, turnos_), (excel_catalogos.CAJEROS, cajeros_)):
        for fila in filas:
            libro[hoja].append(list(fila))
    libro.save(ruta)
    return ruta


def _todo(con):
    return {
        "sucursales": [tuple(r) for r in con.execute(
            "SELECT nombre, clave, direccion, activa FROM sucursal ORDER BY nombre")],
        "turnos": [tuple(r) for r in con.execute(
            "SELECT s.nombre, t.nombre_turno, t.activo, t.orden FROM turno t "
            "JOIN sucursal s USING (id_sucursal) ORDER BY s.nombre, t.orden")],
        "cajeros": [tuple(r) for r in con.execute(
            "SELECT c.nombre, s.nombre, c.activo FROM cajero c "
            "LEFT JOIN sucursal s ON s.id_sucursal = c.id_sucursal_preferida ORDER BY c.nombre")],
    }


# --- descarga -------------------------------------------------------------------

def test_plantilla_vacia_trae_hojas_instrucciones_y_listas(base, tmp_path):
    ruta = excel_catalogos.escribir(base, tmp_path / "p.xlsx")
    libro = openpyxl.load_workbook(ruta)
    assert libro.sheetnames == ["Sucursales", "Turnos", "Cajeros", HOJA_INSTRUCCIONES]
    assert [c.value for c in libro["Sucursales"][1]] == ["Clave", "Nombre", "Dirección", "Activa"]
    assert libro["Sucursales"].max_row == 1  # vacía: sin los datos de la base
    instrucciones = libro[HOJA_INSTRUCCIONES]
    assert (instrucciones["A2"].value, instrucciones["B2"].value) == ("Versión de plantilla", "1")
    assert (instrucciones["A3"].value, instrucciones["B3"].value) == ("Tipo de plantilla", "Catálogos")
    listas = [v.formula1 for v in libro["Cajeros"].data_validations.dataValidation]
    assert '"Sí,No"' in listas and "=Sucursales!$B$2:$B$501" in listas
    assert excel_catalogos.es_plantilla(ruta)


def test_plantilla_de_cortes_no_se_confunde_con_catalogos(base, tmp_path):
    from control_interno.informes.exportar_excel import plantilla_cortes
    ruta = plantilla_cortes(base, 2026, 8, tmp_path / "c.xlsx")
    assert not excel_catalogos.es_plantilla(ruta)
    assert proceso.analizar(base, ruta).tipo == proceso.CORTES


def test_exportar_con_datos_y_reimportar_no_cambia_nada(base, tmp_path):
    ruta = excel_catalogos.escribir(base, tmp_path / "e.xlsx", con_datos=True)
    hoja = openpyxl.load_workbook(ruta)["Sucursales"]
    assert [c.value for c in hoja[2]] == ["100", "CD", None, "Sí"]
    antes = _todo(base)
    a = proceso.analizar(base, ruta)
    assert (a.tipo, a.es_plantilla, a.rechazado, a.validos) == (proceso.CATALOGOS, True, False, 3)
    assert [c.texto for c in a.catalogos.conteos.values()] == ["altas: 0, con cambios: 0, sin cambios: 1"] * 3
    proceso.importar(base, [a], reemplazar=False)
    assert _todo(base) == antes


# --- importación ----------------------------------------------------------------

def test_plantilla_llena_da_de_alta_y_actualiza(base, tmp_path):
    ruta = _plantilla(base, tmp_path,
                      sucursales_=[(1, "Suc 1", "Av. Madero 10", None),   # clave numérica de Excel
                                   (None, "cd", "Bodega", "No")],          # existe: se actualiza
                      turnos_=[("Suc 1", "Matutino", None), ("Suc 1", "Vespertino", "Sí"),
                               ("CD", "Matutino", "no")],
                      cajeros_=[("Luis Pérez", "Suc 1", None), ("Ana López", "Suc 1", "No")])
    a = proceso.analizar(base, ruta)
    assert not a.rechazado, a.problema
    conteos = a.catalogos.conteos
    assert (conteos["Sucursales"].nuevos, conteos["Sucursales"].cambios) == (1, 1)
    assert (conteos["Turnos"].nuevos, conteos["Turnos"].cambios) == (2, 1)
    assert (conteos["Cajeros"].nuevos, conteos["Cajeros"].cambios) == (1, 1)

    resumen = proceso.importar(base, [a], reemplazar=False)
    assert "Sucursales: altas: 1, con cambios: 1, sin cambios: 0" in resumen.texto
    assert "Cortes nuevos" not in resumen.texto
    assert _todo(base) == {
        "sucursales": [("CD", "100", "Bodega", 0), ("Suc 1", "1", "Av. Madero 10", 1)],
        "turnos": [("CD", "Matutino", 0, 0), ("Suc 1", "Matutino", 1, 0),
                   ("Suc 1", "Vespertino", 1, 1)],
        "cajeros": [("Ana López", "Suc 1", 0), ("Luis Pérez", "Suc 1", 1)],
    }
    bitacora = base.execute("SELECT detalles FROM bitacora WHERE accion = 'IMPORTAR_CATALOGOS'")
    assert bitacora.fetchone()[0].startswith("cat.xlsx. Sucursales: altas: 1")


def test_celda_vacia_conserva_el_dato(base, tmp_path):
    ruta = _plantilla(base, tmp_path, sucursales_=[(None, "CD", None, None)],
                      cajeros_=[("Ana López", None, None)])
    proceso.importar(base, [proceso.analizar(base, ruta)], reemplazar=False)
    assert _todo(base)["sucursales"] == [("CD", "100", None, 1)]
    assert _todo(base)["cajeros"] == [("Ana López", "CD", 1)]


@pytest.mark.parametrize("filas, hoja, fila, mensaje", [
    (dict(sucursales_=[(None, None, "Calle 1", "Sí")]), "Sucursales", 2,
     "Debe escribir el nombre de la sucursal."),
    (dict(sucursales_=[(None, "Suc 1", None, None), (None, "suc 1", None, None)]), "Sucursales", 3,
     "La sucursal «suc 1» está repetida en el archivo."),
    (dict(sucursales_=[("100", "Suc 1", None, None)]), "Sucursales", 2,
     "La clave 100 ya la usa otra sucursal."),
    (dict(sucursales_=[(None, "Suc 1", None, "Tal vez")]), "Sucursales", 2,
     "Escriba Sí o No en la columna de estado."),
    (dict(turnos_=[("Suc 9", "Matutino", None)]), "Turnos", 2,
     "La sucursal «Suc 9» no existe; agréguela en la hoja Sucursales."),
    (dict(turnos_=[("CD", None, None)]), "Turnos", 2, "Debe escribir el nombre del turno."),
    (dict(turnos_=[("CD", "Nocturno", None), ("cd", "nocturno", None)]), "Turnos", 3,
     "El turno nocturno de cd está repetido en el archivo."),
    (dict(cajeros_=[("Luis", "Suc 9", None)]), "Cajeros", 2,
     "La sucursal preferida «Suc 9» no existe; agréguela en la hoja Sucursales."),
    (dict(cajeros_=[(None, "CD", "Sí")]), "Cajeros", 2, "Debe escribir el nombre del cajero."),
])
def test_un_error_rechaza_todo_el_archivo(base, tmp_path, filas, hoja, fila, mensaje):
    filas.setdefault("cajeros_", [])
    filas["cajeros_"] = [("Nuevo Cajero", None, None)] + list(filas["cajeros_"])  # fila buena
    if hoja == "Cajeros":
        fila += 1
    antes = _todo(base)
    a = proceso.analizar(base, _plantilla(base, tmp_path, **filas))
    assert a.rechazado
    assert (a.errores[0].hoja, a.errores[0].fila, a.errores[0].mensaje) == (hoja, fila, mensaje)
    assert a.problema.startswith(f"Error de importación en la fila {fila} (hoja {hoja}): ")
    assert a.problema.endswith("No se modificó ningún registro.")
    resumen = proceso.importar(base, [a], reemplazar=False)
    assert resumen.rechazados == ["cat.xlsx"]
    assert _todo(base) == antes


def test_dos_sucursales_intercambian_clave(base, tmp_path):
    sucursales.crear(base, "Suc 1", clave="1")
    ruta = _plantilla(base, tmp_path, sucursales_=[("1", "CD", None, None), ("100", "Suc 1", None, None)])
    a = proceso.analizar(base, ruta)
    assert not a.rechazado, a.problema


def test_otra_version_u_hoja_cambiada_se_rechaza(base, tmp_path):
    ruta = _plantilla(base, tmp_path, cajeros_=[("Luis", None, None)])
    libro = openpyxl.load_workbook(ruta)
    libro[HOJA_INSTRUCCIONES]["B2"] = "0"
    libro.save(ruta)
    assert "versión de la plantilla" in proceso.analizar(base, ruta).problema

    ruta = _plantilla(base, tmp_path, cajeros_=[("Luis", None, None)], nombre="b.xlsx")
    libro = openpyxl.load_workbook(ruta)
    libro["Turnos"]["B1"] = "Horario"
    libro.save(ruta)
    assert "encabezados de la hoja «Turnos»" in proceso.analizar(base, ruta).problema

    ruta = _plantilla(base, tmp_path, nombre="c.xlsx")
    libro = openpyxl.load_workbook(ruta)
    del libro["Cajeros"]
    libro.save(ruta)
    assert "le falta la hoja «Cajeros»" in proceso.analizar(base, ruta).problema


def test_plantilla_vacia_no_se_importa(base, tmp_path):
    a = proceso.analizar(base, excel_catalogos.escribir(base, tmp_path / "v.xlsx"))
    assert a.problema == "La plantilla de catálogos no tiene ningún registro."


def test_catalogos_se_guardan_antes_que_los_cortes(base, tmp_path):
    """Un libro de cortes con una sucursal que trae la plantilla de catálogos del mismo lote."""
    from datetime import datetime
    libro = openpyxl.Workbook()
    hoja = libro.active
    hoja.title = "08"
    for col, valor in enumerate(["Agosto 2026.", "7 Suc 7 Matutino", "Efectivo Retirado"], start=1):
        hoja.cell(3, col, valor)
    hoja.append([datetime(2026, 8, 1), 500, 500])
    hoja.append(["Total"])
    cortes = tmp_path / "cortes.xlsx"
    libro.save(cortes)
    catalogos = _plantilla(base, tmp_path, sucursales_=[("7", "Suc 7", "Centro", None)])

    archivos = [proceso.analizar(base, cortes), proceso.analizar(base, catalogos)]
    resumen = proceso.importar(base, archivos, reemplazar=False)
    assert resumen.nuevos == 1
    fila = base.execute("SELECT clave, direccion FROM sucursal WHERE nombre = 'Suc 7'").fetchone()
    assert tuple(fila) == ("7", "Centro")


def test_sin_empresa_no_se_importa(con, tmp_path):
    ruta = _plantilla(con, tmp_path, sucursales_=[(None, "Suc 1", None, None)])
    a = proceso.analizar(con, ruta)
    with pytest.raises(ValueError, match="empresa"):
        proceso.importar(con, [a], reemplazar=False)
    assert con.execute("SELECT COUNT(*) FROM sucursal").fetchone()[0] == 0
