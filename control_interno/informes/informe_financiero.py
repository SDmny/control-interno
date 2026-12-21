"""Genera el Informe Financiero mensual en Word (RF-30).

Si hay plantilla (el .docx del cliente, ver configuracion 'plantilla_informe'),
se usa su portada: se cambian el mes, el año y el nombre de la empresa,
y las secciones se agregan después. Sin plantilla se hace una portada sencilla.
"""
import io
import re
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

from control_interno.repos import configuracion, datos_reporte, empresa, reportes, resultados
from control_interno.servicios.dinero import formato_mxn
from control_interno.servicios.resultados import porcentaje

from .secciones import SECCIONES

MESES = ["ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO", "JULIO", "AGOSTO",
         "SEPTIEMBRE", "OCTUBRE", "NOVIEMBRE", "DICIEMBRE"]
MESES_CORTOS = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]
_PATRON_MES = re.compile(r"\b(" + "|".join(MESES) + r")\s+\d{4}", re.IGNORECASE)
_PATRON_EMPRESA = re.compile(r"\bempresa\s+(\d{4})", re.IGNORECASE)
_GRIS = "F2F2F2"


# --- utilidades de python-docx ---------------------------------------------
def _parrafos_xml(doc):
    """Todos los párrafos, también los de cuadros de texto y encabezados."""
    partes = [doc.element.body]
    for seccion in doc.sections:
        partes += [seccion.header._element, seccion.footer._element]
    for parte in partes:
        yield from parte.iter(qn("w:p"))


def _reemplazar_en_parrafo(p, patron, nuevo) -> None:
    """Reemplaza aunque Word haya partido el texto en varios 'runs' ("AGOST" + "O")."""
    # Solo los textos propios del párrafo, no los de cuadros de texto anidados.
    textos = [t for t in p.iter(qn("w:t")) if next(t.iterancestors(qn("w:p"))) is p]
    completo = "".join(t.text or "" for t in textos)
    if not textos or not patron.search(completo):
        return
    textos[0].text = patron.sub(nuevo, completo)
    textos[0].set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    for t in textos[1:]:
        t.text = ""


def _sombrear(celda, color: str) -> None:
    tc_pr = celda._tc.get_or_add_tcPr()
    sombra = OxmlElement("w:shd")
    sombra.set(qn("w:val"), "clear")
    sombra.set(qn("w:color"), "auto")
    sombra.set(qn("w:fill"), color)
    tc_pr.append(sombra)


def _tabla(doc, encabezados: list[str], filas: list[list], total: list | None = None):
    tabla = doc.add_table(rows=1, cols=len(encabezados))
    if "Table Grid" in {st.name for st in doc.styles}:
        tabla.style = "Table Grid"
    tamano = Pt(9) if len(encabezados) <= 7 else Pt(7)
    tabla.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, texto in enumerate(encabezados):
        celda = tabla.rows[0].cells[i]
        celda.text = texto
        celda.paragraphs[0].runs[0].bold = True
        _sombrear(celda, _GRIS)
    for fila in filas + ([total] if total else []):
        celdas = tabla.add_row().cells
        for i, valor in enumerate(fila):
            celdas[i].text = "" if valor is None else str(valor)
            if i > 0:
                celdas[i].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
    if total:
        for celda in tabla.rows[-1].cells:
            for run in celda.paragraphs[0].runs:
                run.bold = True
    for fila in tabla.rows:
        for celda in fila.cells:
            for run in celda.paragraphs[0].runs:
                run.font.size = tamano
    return tabla


def _titulo(doc, texto: str, nivel: int) -> None:
    """Usa los estilos de título de la plantilla; si no los tiene (Word en español), los imita."""
    existentes = {st.name for st in doc.styles}
    for nombre in (f"Heading {nivel}", f"Título {nivel}"):
        if nombre in existentes:
            doc.add_paragraph(texto, style=nombre)
            return
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(14 if nivel == 1 else 8)
    p.paragraph_format.keep_with_next = True
    run = p.add_run(texto)
    run.bold = True
    run.font.size = Pt(16 if nivel == 1 else 13)


def _m(centavos: int | None) -> str:
    return "" if centavos is None else formato_mxn(centavos)


def _p(centavos: int) -> str:
    """Pesos sin centavos, para las tablas anuales de 12 columnas."""
    return f"{round(centavos / 100):,}"


def _nota(doc, texto: str) -> None:
    run = doc.add_paragraph().add_run(texto)
    run.italic = True
    run.font.size = Pt(9)
    run.font.color.rgb = RGBColor(0x6F, 0x65, 0x72)


# --- secciones -----------------------------------------------------------------
def _estado_resultados(doc, con, anio, mes):
    filas, tot = [], {"ventas": 0, "costo": 0, "gastos": 0, "utilidad": 0}
    for r in reportes.resultados_mes(con, anio, mes):
        pct = porcentaje(r["utilidad"], r["ventas"]) if r["utilidad"] is not None else None
        filas.append([r["sucursal"], _m(r["ventas"]), _m(r["costo"]), _m(r["gastos"]),
                      _m(r["utilidad"]), "" if pct is None else f"{pct:.2f} %"])
        for k in tot:
            tot[k] += r[k] or 0
    if not filas:
        _nota(doc, "Sin ventas registradas en el periodo.")
        return
    pct = porcentaje(tot["utilidad"], tot["ventas"])
    _tabla(doc, ["Sucursal", "Ventas", "Costo de mercancía", "Gastos de operación", "Utilidad neta", "%"],
           filas, ["Total", _m(tot["ventas"]), _m(tot["costo"]), _m(tot["gastos"]),
                   _m(tot["utilidad"]), "" if pct is None else f"{pct:.2f} %"])


def _analiticos(doc, con, anio, mes):
    filas, total = [], 0
    for v in reportes.ventas_mes(con, anio, mes):
        filas.append([v["sucursal"], v["turno"] or "", _m(v["ventas"])])
        total += v["ventas"] or 0
    if not filas:
        _nota(doc, "Sin ventas registradas en el periodo.")
        return
    _tabla(doc, ["Sucursal", "Turno", "Ventas del mes"], filas, ["Total", "", _m(total)])

    # Acumulado del año por sucursal
    acumulado: dict[str, list[int]] = {}
    for m in range(1, mes + 1):
        for v in reportes.ventas_mes(con, anio, m):
            acumulado.setdefault(v["sucursal"], [0] * mes)[m - 1] += v["ventas"] or 0
    doc.add_paragraph()
    doc.add_paragraph(f"Ventas acumuladas {anio} (pesos)").runs[0].bold = True
    _tabla(doc, ["Sucursal"] + MESES_CORTOS[:mes] + ["Total"],
           [[s] + [_p(x) for x in meses] + [_p(sum(meses))] for s, meses in sorted(acumulado.items())])
    _grafica_ventas(doc, acumulado, anio)


def _grafica_ventas(doc, acumulado: dict[str, list[int]], anio: int) -> None:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return
    nombres = sorted(acumulado)
    valores = [sum(acumulado[n]) / 100 for n in nombres]
    fig, ax = plt.subplots(figsize=(6.5, 3))
    ax.bar(nombres, valores, color="#6B2A5F")
    ax.set_title(f"Ventas totales {anio} por sucursal", fontsize=10)
    ax.yaxis.set_major_formatter(matplotlib.ticker.StrMethodFormatter("${x:,.0f}"))
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(labelsize=8)
    fig.tight_layout()
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=200)
    plt.close(fig)
    buffer.seek(0)
    doc.add_paragraph()
    doc.add_picture(buffer, width=Pt(450))


def _gasto_global(doc, con, anio, mes):
    por_mes = [0] * mes
    for g in reportes.gastos_anuales(con, anio, mes):
        por_mes[g["mes"] - 1] += g["gastos"]
    if not any(por_mes):
        _nota(doc, "Sin gastos de operación capturados.")
        return
    _tabla(doc, ["Mes", "Gastos de operación"],
           [[MESES_CORTOS[i], _m(x)] for i, x in enumerate(por_mes)], ["Total", _m(sum(por_mes))])


def _gasto_sucursal(doc, con, anio, mes):
    tabla: dict[str, list[int]] = {}
    for g in reportes.gastos_anuales(con, anio, mes):
        tabla.setdefault(g["sucursal"], [0] * mes)[g["mes"] - 1] += g["gastos"]
    if not tabla:
        _nota(doc, "Sin gastos de operación capturados.")
        return
    _nota(doc, "Cifras en pesos.")
    _tabla(doc, ["Sucursal"] + MESES_CORTOS[:mes] + ["Total"],
           [[s] + [_p(x) for x in v] + [_p(sum(v))] for s, v in sorted(tabla.items())])


def _llenado(doc, con, periodo, clave):
    renglones = datos_reporte.listar(con, periodo, clave)
    if not renglones:
        _nota(doc, "Sin información capturada.")
        return
    con_importe = any(r["importe"] is not None for r in renglones)
    con_nota = any(r["nota"] for r in renglones)
    encabezados = ["Concepto"] + (["Importe"] if con_importe else []) + (["Nota"] if con_nota else [])
    filas = []
    for r in renglones:
        fila = [r["concepto"]]
        if con_importe:
            fila.append(_m(r["importe"]))
        if con_nota:
            fila.append(r["nota"] or "")
        filas.append(fila)
    total = None
    if con_importe:
        total = ["Total", _m(sum(r["importe"] or 0 for r in renglones))] + ([""] if con_nota else [])
    _tabla(doc, encabezados, filas, total)


_AUTOMATICAS = {
    "estado_resultados": _estado_resultados,
    "analiticos_ventas": _analiticos,
    "gasto_anual_global": _gasto_global,
    "gasto_anual_sucursal": _gasto_sucursal,
}


# --- documento ---------------------------------------------------------------
def generar(con, anio: int, mes: int, salida: Path | str, plantilla: Path | str | None = None) -> Path:
    datos_empresa = empresa.obtener(con)
    nombre = datos_empresa["nombre"] if datos_empresa else "Empresa"
    plantilla = plantilla or configuracion.leer(con, "plantilla_informe") or None
    mes_texto = f"{MESES[mes - 1]} {anio}"

    if plantilla and Path(plantilla).exists():
        doc = Document(str(plantilla))
        for p in _parrafos_xml(doc):
            _reemplazar_en_parrafo(p, _PATRON_MES, mes_texto)
            _reemplazar_en_parrafo(p, _PATRON_EMPRESA, f"{nombre} {anio}")
        doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    else:
        doc = Document()
        titulo = doc.add_paragraph()
        titulo.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = titulo.add_run(f"{nombre} {anio}\nInforme Financiero\n{mes_texto}")
        run.bold = True
        run.font.size = Pt(24)
        doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    periodo = f"{anio:04d}-{mes:02d}"
    grupo_actual = None
    for s in SECCIONES:
        if s.grupo and s.grupo != grupo_actual:
            _titulo(doc, s.grupo, 1)
            grupo_actual = s.grupo
        _titulo(doc, s.titulo, 1 if s.grupo is None else 2)
        if s.tipo == "auto":
            _AUTOMATICAS[s.clave](doc, con, anio, mes)
        else:
            _llenado(doc, con, periodo, s.clave)

    salida = Path(salida)
    doc.save(str(salida))
    with con:
        con.execute("INSERT INTO reportes_generados (tipo, periodo, ruta_archivo) VALUES (?, ?, ?)",
                    ("INFORME_FINANCIERO", periodo, str(salida)))
    return salida


def generar_estado_resultados(con, anio: int, mes: int, salida: Path | str) -> Path:
    """RF-28: solo el Estado de Resultados del mes, con el mismo formato del Informe Financiero."""
    datos_empresa = empresa.obtener(con)
    nombre = datos_empresa["nombre"] if datos_empresa else "Empresa"
    doc = Document()
    titulo = doc.add_paragraph()
    titulo.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = titulo.add_run(f"{nombre} {anio}\nEstado de Resultados\n{MESES[mes - 1]} {anio}")
    run.bold = True
    run.font.size = Pt(18)
    _titulo(doc, "Estado de Resultados", 1)
    _estado_resultados(doc, con, anio, mes)
    manuales = [r["sucursal"] for r in reportes.resultados_mes(con, anio, mes)
                if r["ventas_manual"] or r["utilidad_manual"]]
    if manuales:
        _nota(doc, "Cifras capturadas manualmente (no calculadas por el programa): "
                   + ", ".join(manuales) + ".")
    salida = Path(salida)
    doc.save(str(salida))
    resultados.registrar_generado(con, anio, mes, str(salida))
    return salida
