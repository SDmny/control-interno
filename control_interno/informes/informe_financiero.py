"""Genera el Informe Financiero mensual en Word (RF-30) y los reportes sueltos.

Si hay plantilla (el .docx del cliente, ver configuracion 'plantilla_informe'),
el informe completo usa su portada: se cambian el mes, el año y el nombre de la empresa,
y las secciones se agregan después. Sin plantilla, o en un reporte de una sola parte,
se hace una portada sencilla.

Si al periodo le faltan datos (RF-30, situación anormal) el documento lo dice al inicio y
resalta en amarillo los meses o sucursales que faltan.
"""
import re
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

from control_interno.repos import configuracion, datos_reporte, empresa, reportes, resultados
from control_interno.servicios import acceso
from control_interno.servicios.dinero import formato_mxn
from control_interno.servicios.resultados import porcentaje

from . import graficas
from .secciones import POR_CLAVE, SECCIONES, TIPOS_POR_CLAVE, TipoReporte

MESES = ["ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO", "JULIO", "AGOSTO",
         "SEPTIEMBRE", "OCTUBRE", "NOVIEMBRE", "DICIEMBRE"]
MESES_CORTOS = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]
_PATRON_MES = re.compile(r"\b(" + "|".join(MESES) + r")\s+\d{4}", re.IGNORECASE)
_PATRON_EMPRESA = re.compile(r"\bempresa\s+(\d{4})", re.IGNORECASE)
_GRIS = "F2F2F2"
_ENCABEZADO = "F3E6F0"   # ciruela claro, color de la marca
_RESALTE = "FFF1C2"      # amarillo suave: dato faltante
_ANCHO_GRAFICA = Pt(450)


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


def _tabla(doc, encabezados: list[str], filas: list[list], total: list | None = None,
           resaltar_columnas: set[int] = frozenset(), resaltar_filas: set[int] = frozenset()):
    """Tabla con encabezado sombreado y total en negritas. resaltar_* = índices en amarillo
    (columnas de meses faltantes, filas de sucursales sin captura)."""
    tabla = doc.add_table(rows=1, cols=len(encabezados))
    if "Table Grid" in {st.name for st in doc.styles}:
        tabla.style = "Table Grid"
    tamano = Pt(9) if len(encabezados) <= 7 else Pt(7)
    tabla.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, texto in enumerate(encabezados):
        celda = tabla.rows[0].cells[i]
        celda.text = texto
        celda.paragraphs[0].runs[0].bold = True
        _sombrear(celda, _RESALTE if i in resaltar_columnas else _ENCABEZADO)
    for r, fila in enumerate(filas + ([total] if total else [])):
        celdas = tabla.add_row().cells
        for i, valor in enumerate(fila):
            celdas[i].text = "" if valor is None else str(valor)
            if i > 0:
                celdas[i].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
            if (i in resaltar_columnas or r in resaltar_filas) and r < len(filas):
                _sombrear(celdas[i], _RESALTE)
    if total:
        for celda in tabla.rows[-1].cells:
            _sombrear(celda, _GRIS)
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
def _estado_resultados(doc, con, anio, mes, faltan, grafica=True):
    filas, tot = [], {"ventas": 0, "costo": 0, "gastos": 0, "utilidad": 0}
    sin_captura = set()
    datos = reportes.resultados_mes(con, anio, mes)
    for i, r in enumerate(datos):
        if r["ventas"] and r["utilidad"] is None:
            sin_captura.add(i)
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
                   _m(tot["utilidad"]), "" if pct is None else f"{pct:.2f} %"],
           resaltar_filas=sin_captura)
    if sin_captura:
        _nota(doc, "Resaltado: sucursales sin costo de mercancía ni gastos de operación capturados.")
    manuales = [r["sucursal"] for r in datos if r["ventas_manual"] or r["utilidad_manual"]]
    if manuales:
        _nota(doc, "Cifras capturadas manualmente (no calculadas por el programa): "
                   + ", ".join(manuales) + ".")
    if grafica:
        _imagen(doc, graficas.ganancia_neta(reportes.utilidad_por_mes(con, anio, mes), anio))


def _imagen(doc, figura) -> None:
    doc.add_paragraph()
    doc.add_picture(graficas.a_png(figura), width=_ANCHO_GRAFICA)


def _columnas_faltantes(faltan: dict[int, list[str]], mes: int, motivo: str) -> set[int]:
    """Meses (1 = enero, también el índice de su columna) a los que les falta `motivo`
    ("sin ventas" o "sin costo y gastos"); cada tabla resalta solo lo que le toca."""
    return {m for m, detalles in faltan.items() if 1 <= m <= mes and any(motivo in d for d in detalles)}


def _analiticos(doc, con, anio, mes, faltan):
    filas, total = [], 0
    for v in reportes.ventas_mes(con, anio, mes):
        filas.append([v["sucursal"], v["turno"] or "", _m(v["ventas"])])
        total += v["ventas"] or 0
    if not filas:
        _nota(doc, "Sin ventas registradas en el periodo.")
        return
    _tabla(doc, ["Sucursal", "Turno", "Ventas del mes"], filas, ["Total", "", _m(total)])
    _imagen(doc, graficas.ventas_turno(reportes.ventas_por_turno(con, anio, mes), anio, mes))

    # Acumulado del año por sucursal
    acumulado = reportes.ventas_acumuladas(con, anio, mes)
    doc.add_paragraph()
    doc.add_paragraph(f"Ventas acumuladas {anio} (pesos)").runs[0].bold = True
    _tabla(doc, ["Sucursal"] + MESES_CORTOS[:mes] + ["Total"],
           [[s] + [_p(x) for x in meses] + [_p(sum(meses))] for s, meses in sorted(acumulado.items())],
           resaltar_columnas=_columnas_faltantes(faltan, mes, "sin ventas"))
    _imagen(doc, graficas.ventas_sucursal(acumulado, anio, mes))


def _gasto_global(doc, con, anio, mes, faltan):
    por_mes = [0] * mes
    for g in reportes.gastos_anuales(con, anio, mes):
        por_mes[g["mes"] - 1] += g["gastos"]
    if not any(por_mes):
        _nota(doc, "Sin gastos de operación capturados.")
        return
    _tabla(doc, ["Mes", "Gastos de operación"],
           [[MESES_CORTOS[i], _m(x)] for i, x in enumerate(por_mes)], ["Total", _m(sum(por_mes))],
           resaltar_filas={m - 1 for m in _columnas_faltantes(faltan, mes, "sin costo y gastos")})


def _gasto_sucursal(doc, con, anio, mes, faltan):
    tabla: dict[str, list[int]] = {}
    for g in reportes.gastos_anuales(con, anio, mes):
        tabla.setdefault(g["sucursal"], [0] * mes)[g["mes"] - 1] += g["gastos"]
    if not tabla:
        _nota(doc, "Sin gastos de operación capturados.")
        return
    _nota(doc, "Cifras en pesos.")
    _tabla(doc, ["Sucursal"] + MESES_CORTOS[:mes] + ["Total"],
           [[s] + [_p(x) for x in v] + [_p(sum(v))] for s, v in sorted(tabla.items())],
           resaltar_columnas=_columnas_faltantes(faltan, mes, "sin costo y gastos"))


def _llenado(doc, con, periodo, clave):
    """Tabla con los renglones del formulario (RF-31). Solo salen las columnas que tienen datos."""
    renglones = datos_reporte.listar(con, periodo, clave)
    if not renglones:
        _nota(doc, "Sin información capturada.")
        return
    col = POR_CLAVE[clave].columnas
    usadas = [("concepto", col.concepto)]
    for campo, titulo in (("fecha", col.fecha or "Fecha"), ("importe", col.importe or "Importe"),
                          ("nota", col.nota or "Nota")):
        if any(r[campo] not in (None, "") for r in renglones):
            usadas.append((campo, titulo))
    texto = {"concepto": lambda r: r["concepto"], "nota": lambda r: r["nota"] or "",
             "fecha": lambda r: datos_reporte.fecha_a_texto(r["fecha"]), "importe": lambda r: _m(r["importe"])}
    filas = [[texto[c](r) for c, _ in usadas] for r in renglones]
    total = None
    if any(c == "importe" for c, _ in usadas):
        suma = _m(sum(r["importe"] or 0 for r in renglones))
        total = ["Total"] + [suma if c == "importe" else "" for c, _ in usadas[1:]]
    tabla = _tabla(doc, [t for _, t in usadas], filas, total)
    for fila in tabla.rows:  # el texto (nota, detalle) va a la izquierda
        for i, (c, _) in enumerate(usadas):
            if c == "nota":
                fila.cells[i].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.LEFT


_AUTOMATICAS = {
    "estado_resultados": _estado_resultados,
    "analiticos_ventas": _analiticos,
    "gasto_anual_global": _gasto_global,
    "gasto_anual_sucursal": _gasto_sucursal,
}


# --- documento ---------------------------------------------------------------
def _nombre_empresa(con) -> str:
    datos_empresa = empresa.obtener(con)
    return datos_empresa["nombre"] if datos_empresa else "Empresa"


def _portada_sencilla(doc, nombre: str, anio: int, titulo: str, mes_texto: str, tamano: int = 24) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(f"{nombre} {anio}\n{titulo}\n{mes_texto}")
    run.bold = True
    run.font.size = Pt(tamano)


def _responsable(doc, con) -> None:
    """RF-02: el nombre del contador sale como responsable al final del documento."""
    nombre = acceso.nombre_contador(con)
    if not nombre:
        return
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p.paragraph_format.space_before = Pt(24)
    p.add_run("Elaboró: ").bold = True
    p.add_run(nombre)


def _aviso_incompleto(doc, faltan: dict[int, list[str]]) -> None:
    """Primera página después de la portada: qué falta, para que el lector lo sepa."""
    p = doc.add_paragraph()
    run = p.add_run("Información incompleta")
    run.bold = True
    run.font.size = Pt(12)
    _nota(doc, "Los meses y sucursales de esta lista aparecen resaltados en amarillo en las tablas.")
    for mes, detalles in faltan.items():
        doc.add_paragraph(f"{MESES[mes - 1].capitalize()}: " + "; ".join(detalles) + ".",
                          style="List Bullet" if "List Bullet" in {st.name for st in doc.styles} else None)


def generar(con, anio: int, mes: int, salida: Path | str, plantilla: Path | str | None = None,
            tipo: str | TipoReporte = "INFORME_FINANCIERO") -> Path:
    """Arma el .docx del tipo pedido (ver secciones.TIPOS) y lo registra en reportes_generados."""
    tipo = TIPOS_POR_CLAVE[tipo] if isinstance(tipo, str) else tipo
    nombre = _nombre_empresa(con)
    plantilla = plantilla or configuracion.leer(con, "plantilla_informe") or None
    mes_texto = f"{MESES[mes - 1]} {anio}"

    if tipo.completo and plantilla and Path(plantilla).exists():
        doc = Document(str(plantilla))
        for p in _parrafos_xml(doc):
            _reemplazar_en_parrafo(p, _PATRON_MES, mes_texto)
            _reemplazar_en_parrafo(p, _PATRON_EMPRESA, f"{nombre} {anio}")
    else:
        doc = Document()
        titulo = "Informe Financiero" if tipo.completo else tipo.nombre
        _portada_sencilla(doc, nombre, anio, titulo, mes_texto, 24 if tipo.completo else 18)
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    faltan = reportes.meses_faltantes(con, anio, mes, tipo.secciones)
    if faltan:
        _aviso_incompleto(doc, faltan)

    periodo = f"{anio:04d}-{mes:02d}"
    grupo_actual = None
    varios = len(tipo.secciones) > 1
    for s in SECCIONES:
        if s.clave not in tipo.secciones:
            continue
        if varios and s.grupo and s.grupo != grupo_actual:
            _titulo(doc, s.grupo, 1)
            grupo_actual = s.grupo
        _titulo(doc, s.titulo, 1 if (s.grupo is None or not varios) else 2)
        if s.tipo == "auto":
            _AUTOMATICAS[s.clave](doc, con, anio, mes, faltan)
        else:
            _llenado(doc, con, periodo, s.clave)
    _responsable(doc, con)

    salida = Path(salida)
    doc.save(str(salida))
    if tipo.clave == "ESTADO_RESULTADOS":
        resultados.registrar_generado(con, anio, mes, str(salida))  # guarda también la foto (RF-28)
    else:
        with con:
            con.execute("INSERT INTO reportes_generados (tipo, periodo, ruta_archivo) VALUES (?, ?, ?)",
                        (tipo.clave, periodo, str(salida)))
    return salida


def generar_estado_resultados(con, anio: int, mes: int, salida: Path | str) -> Path:
    """RF-28: solo el Estado de Resultados del mes, con el mismo formato del Informe Financiero."""
    doc = Document()
    _portada_sencilla(doc, _nombre_empresa(con), anio, "Estado de Resultados", f"{MESES[mes - 1]} {anio}", 18)
    _titulo(doc, "Estado de Resultados", 1)
    _estado_resultados(doc, con, anio, mes, {}, grafica=False)
    _responsable(doc, con)
    salida = Path(salida)
    doc.save(str(salida))
    resultados.registrar_generado(con, anio, mes, str(salida))
    return salida
