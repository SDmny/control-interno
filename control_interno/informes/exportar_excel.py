"""Exporta los cortes al mismo formato del libro "Cortes Sucursales" (RF-32).

Una hoja por mes, un bloque de columnas por sucursal y turno, con las
fórmulas de diferencia, totales y total a depositar, para que el contador
pueda seguir trabajando en Excel si lo necesita. El archivo se puede volver
a importar con importacion.excel_cortes.

Cada libro lleva la hoja "Instrucciones" con la versión de la plantilla; al importar,
un archivo de otra versión se rechaza (RF-32).
"""
import calendar
from datetime import date
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from control_interno.importacion.comun import HOJA_INSTRUCCIONES, VERSION_PLANTILLA
from control_interno.repos import empresa

MESES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto",
         "Septiembre", "Octubre", "Noviembre", "Diciembre"]
CAMPOS = [  # encabezado, columna de registro_diario
    ("Efectivo Retirado", "total_efectivo"),
    ("Tarjeta Sant", "total_tarjeta"),
    ("Vale Dif", "vale_diferencia"),
    ("Salidas, Gastos o Caducados", "salida_adicional"),
]
FORMATO = '#,##0.00;[Red]-#,##0.00'
_ENCABEZADO = PatternFill("solid", fgColor="F3E6F0")


def _turnos(con) -> list[tuple[int, str, int, str, str | None]]:
    return con.execute(
        """
        SELECT s.id_sucursal, s.nombre, t.id_turno, t.nombre_turno, s.clave
        FROM turno t JOIN sucursal s USING (id_sucursal)
        WHERE t.activo = 1 AND s.activa = 1
        ORDER BY s.nombre, CASE t.nombre_turno WHEN 'Matutino' THEN 0 WHEN 'Vespertino' THEN 1 ELSE 2 END
        """).fetchall()


def _hoja_mes(libro, con, anio: int, mes: int, titulo_empresa: str, con_datos: bool = True) -> None:
    hoja = libro.create_sheet(f"{mes:02d}")
    dias = calendar.monthrange(anio, mes)[1]
    fila_total = 4 + dias
    hoja["A1"] = titulo_empresa
    hoja["A2"] = "Corte de Caja Sucursales"
    hoja["A3"] = f"{MESES[mes - 1]} {anio}."
    hoja["A1"].font = Font(bold=True)
    for d in range(1, dias + 1):
        celda = hoja.cell(3 + d, 1, date(anio, mes, d))
        celda.number_format = "dd/mm/yyyy"
    hoja.cell(fila_total, 1, "Total").font = Font(bold=True)

    datos = {}
    for r in con.execute(
            "SELECT * FROM registro_diario WHERE fecha BETWEEN ? AND ?",
            (f"{anio:04d}-{mes:02d}-01", f"{anio:04d}-{mes:02d}-31")):
        if con_datos:
            datos[(r["id_turno"], int(r["fecha"][8:10]))] = r

    col = 2
    ventas_cols, tarjeta_cols, efectivo_cols, resta_cols = [], [], [], []
    for _, nombre, id_turno, turno, clave in _turnos(con):
        etiqueta = f"{clave + ' ' if clave else ''}{nombre} {turno}"
        columnas = [(etiqueta, "total_ventas")] + CAMPOS + [("Diferencia en corte", None)]
        letras = [get_column_letter(col + i) for i in range(len(columnas))]
        for i, (encabezado, campo) in enumerate(columnas):
            c = hoja.cell(3, col + i, encabezado)
            c.font = Font(bold=True)
            c.fill = _ENCABEZADO
            c.alignment = Alignment(wrap_text=True, vertical="center")
            hoja.column_dimensions[letras[i]].width = 12
            for d in range(1, dias + 1):
                fila = 3 + d
                if campo:
                    r = datos.get((id_turno, d))
                    valor = r[campo] / 100 if r and r[campo] else None
                    celda = hoja.cell(fila, col + i, valor)
                else:  # = -venta + efectivo + tarjeta + vale + salidas
                    v, *resto = letras[:-1]
                    celda = hoja.cell(fila, col + i, f"=-{v}{fila}+" + "+".join(f"{x}{fila}" for x in resto))
                celda.number_format = FORMATO
            total = hoja.cell(fila_total, col + i, f"=SUM({letras[i]}4:{letras[i]}{fila_total - 1})")
            total.number_format = FORMATO
            total.font = Font(bold=True)
        ventas_cols.append(letras[0])
        efectivo_cols.append(letras[1])
        tarjeta_cols.append(letras[2])
        resta_cols += [letras[2], letras[3], letras[4]]
        col += len(columnas)

    # Resumen por día: total a depositar = ventas - tarjeta - vales - salidas (todas las sucursales)
    resumen = [
        ("Total a depositar", lambda f: "=" + "+".join(f"{c}{f}" for c in ventas_cols)
         + "".join(f"-{c}{f}" for c in resta_cols)),
        ("Tarjeta Sant", lambda f: "=" + "+".join(f"{c}{f}" for c in tarjeta_cols)),
        ("Efvo recibido", lambda f: "=" + "+".join(f"{c}{f}" for c in efectivo_cols)),
    ]
    if ventas_cols:
        for i, (encabezado, formula) in enumerate(resumen):
            c = hoja.cell(3, col + i, encabezado)
            c.font = Font(bold=True)
            c.fill = _ENCABEZADO
            for f in range(4, fila_total + 1):
                hoja.cell(f, col + i, formula(f)).number_format = FORMATO
        hoja.cell(3, col + 3, "Día").font = Font(bold=True)
        for d in range(1, dias + 1):
            hoja.cell(3 + d, col + 3, d)
    hoja.freeze_panes = "B4"
    hoja.column_dimensions["A"].width = 12
    hoja.row_dimensions[3].height = 45


INSTRUCCIONES = [
    "Plantilla de cortes de caja de Control Interno.",
    "Hay una hoja por mes. Cada sucursal y turno ocupa un bloque de columnas que empieza con "
    "\"<Sucursal> Matutino\" o \"<Sucursal> Vespertino\"; el número de esa columna es la venta del turno.",
    "Escriba los importes en pesos (ej. 1234.50). Las salidas y el vale pueden ser negativos; "
    "la venta, el efectivo y la tarjeta no.",
    "No cambie los encabezados de la fila 3 ni las fechas de la columna A.",
    "Las columnas \"Diferencia en corte\", \"Total a depositar\" y la fila \"Total\" son fórmulas: "
    "el programa las vuelve a calcular.",
    "Al importar, si alguna fila tiene error se rechaza todo el archivo y no se modifica ningún registro.",
    "No cambie el nombre de esta hoja ni la versión.",
]


def _hoja_instrucciones(libro) -> None:
    hoja = libro.create_sheet(HOJA_INSTRUCCIONES)
    hoja["A1"] = "Control Interno"
    hoja["A1"].font = Font(bold=True, size=13)
    hoja["A2"] = "Versión de plantilla"
    hoja["B2"] = VERSION_PLANTILLA
    hoja["A3"], hoja["B3"] = "Tipo de plantilla", "Cortes"
    hoja["A2"].font = hoja["A3"].font = Font(bold=True)
    for i, texto in enumerate(INSTRUCCIONES, start=4):
        hoja.cell(i, 1, f"{i - 3}. {texto}")
    hoja.column_dimensions["A"].width = 110


def _libro(con, anio: int, meses: list[int], con_datos: bool) -> openpyxl.Workbook:
    datos_empresa = empresa.obtener(con)
    titulo = f"{datos_empresa['nombre'] if datos_empresa else 'Empresa'} {anio}"
    libro = openpyxl.Workbook()
    libro.remove(libro.active)
    for mes in meses:
        _hoja_mes(libro, con, anio, mes, titulo, con_datos)
    _hoja_instrucciones(libro)
    return libro


def exportar_cortes(con, anio: int, meses: list[int], salida: Path | str) -> Path:
    """Cortes de los meses pedidos, con el formato del libro actual (RF-32, exportar)."""
    salida = Path(salida)
    _libro(con, anio, meses, con_datos=True).save(salida)
    return salida


def plantilla_cortes(con, anio: int, mes: int, salida: Path | str) -> Path:
    """Plantilla vacía de un mes con las sucursales y turnos activos (RF-32, descargar plantilla)."""
    salida = Path(salida)
    _libro(con, anio, [mes], con_datos=False).save(salida)
    return salida


def exportar_vista(titulo: str, subtitulo: str, columnas: list[str], filas: list[list],
                   salida: Path | str, totales: list | None = None,
                   importes: set[int] | None = None) -> Path:
    """Exporta la tabla que se ve en pantalla (Corte del mes, Faltantes) a una hoja de Excel.

    filas: valores tal cual (texto, fechas o importes en centavos). Las columnas de `importes`
    se escriben en pesos con formato de moneda; un importe vacío se escribe como 0 (RF-18).
    """
    salida = Path(salida)
    importes = importes or set()
    libro = openpyxl.Workbook()
    hoja = libro.active
    hoja.title = "Vista"
    hoja["A1"] = titulo
    hoja["A1"].font = Font(bold=True, size=12)
    hoja["A2"] = subtitulo
    for c, nombre in enumerate(columnas, start=1):
        celda = hoja.cell(4, c, nombre)
        celda.font = Font(bold=True)
        celda.fill = _ENCABEZADO
        hoja.column_dimensions[get_column_letter(c)].width = max(12, len(nombre) + 2)

    def escribir(fila_excel: int, valores: list, negrita: bool = False) -> None:
        for c, valor in enumerate(valores, start=1):
            if c - 1 in importes:
                valor = (valor or 0) / 100
            celda = hoja.cell(fila_excel, c, valor)
            if c - 1 in importes:
                celda.number_format = FORMATO
            elif isinstance(valor, date):
                celda.number_format = "dd/mm/yyyy"
            if negrita:
                celda.font = Font(bold=True)

    for i, valores in enumerate(filas, start=5):
        escribir(i, valores)
    if totales is not None:
        escribir(5 + len(filas), totales, negrita=True)
    hoja.freeze_panes = "A5"
    libro.save(salida)
    return salida
