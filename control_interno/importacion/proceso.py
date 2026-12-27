"""Flujo de importación de la pantalla (RF-32 y RF-33), sin Qt.

1. analizar(): lee cada archivo, reconoce su formato y cuenta lo válido, lo que tiene error y
   los cortes que ya existen en la base. No toca la base.
2. importar(): guarda todos los archivos aceptados en UNA transacción; si algo falla, no se
   modifica ningún registro.
3. exportar_errores(): pasa las filas con error a un Excel para corregirlas.

Dos reglas, según la ERS:
  * Plantilla oficial (archivo exportado por el programa, RF-32): si tiene errores o es de otra
    versión, se rechaza completo.
  * La plantilla de catálogos (sucursales, turnos y cajeros) sigue la misma regla y se guarda
    antes que los cortes, para que estos encuentren las sucursales nuevas.
  * Libros actuales del contador (RF-33): se importan las filas válidas y las que tienen error se
    listan para corregirlas.
"""
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import openpyxl
from openpyxl.styles import Font

from control_interno.repos import cierres

from . import excel_catalogos, excel_concentrado, excel_cortes, guardar
from .comun import VERSION_PLANTILLA

CORTES = "cortes"
CONCENTRADO = "concentrado"
CATALOGOS = "catalogos"
DESCONOCIDO = "desconocido"

MSG_FORMATO = ("No se reconoce el formato del archivo. Debe ser el libro de cortes, el concentrado "
               "de ventas anual o una plantilla de Control Interno (cortes o catálogos).")


@dataclass
class Archivo:
    ruta: Path
    tipo: str = DESCONOCIDO
    cortes: excel_cortes.Resultado | None = None
    concentrado: excel_concentrado.Resultado | None = None
    catalogos: excel_catalogos.Resultado | None = None
    existentes: int = 0          # cortes que ya están en la base
    problema: str | None = None  # error de todo el archivo

    @property
    def nombre(self) -> str:
        return self.ruta.name

    @property
    def es_plantilla(self) -> bool:
        return bool(self.catalogos or (self.cortes and self.cortes.es_plantilla))

    @property
    def errores(self) -> list[excel_cortes.ErrorFila]:
        if self.catalogos:
            return self.catalogos.errores
        return self.cortes.errores if self.cortes else []

    @property
    def validos(self) -> int:
        if self.cortes:
            return len(self.cortes.cortes)
        if self.concentrado:
            return len(self.concentrado.ventas) + len(self.concentrado.utilidades)
        if self.catalogos and not self.catalogos.errores:
            return self.catalogos.filas
        return 0

    @property
    def rechazado(self) -> bool:
        return self.problema is not None

    @property
    def descripcion(self) -> str:
        if self.tipo == CORTES:
            return "Plantilla de Control Interno" if self.es_plantilla else "Libro de cortes"
        if self.tipo == CONCENTRADO:
            return "Concentrado de ventas anual"
        if self.tipo == CATALOGOS:
            return "Plantilla de catálogos"
        return "Formato no reconocido"


@dataclass
class Resumen:
    nuevos: int = 0
    reemplazados: int = 0
    omitidos: int = 0
    con_error: int = 0
    mensuales: int = 0   # ventas y utilidades mensuales del concentrado
    catalogos: dict[str, excel_catalogos.Conteo] = field(default_factory=dict)
    rechazados: list[str] = field(default_factory=list)

    @property
    def texto(self) -> str:
        partes = []
        if self.catalogos:
            partes += [f"{hoja}: {c.texto}" for hoja, c in self.catalogos.items()]
        if not self.catalogos or self.nuevos or self.reemplazados or self.omitidos or self.con_error:
            partes += [f"Cortes nuevos: {self.nuevos}", f"reemplazados: {self.reemplazados}",
                       f"omitidos por existir: {self.omitidos}", f"filas con error: {self.con_error}"]
        if self.mensuales:
            partes.append(f"datos mensuales del concentrado: {self.mensuales}")
        texto = "Importación terminada. " + " · ".join(partes) + "."
        if self.rechazados:
            texto += " Archivos rechazados: " + ", ".join(self.rechazados) + "."
        return texto


def analizar(con, ruta: Path | str, mapeo: dict[str, str] | None = None) -> Archivo:
    archivo = Archivo(Path(ruta))
    try:
        if excel_catalogos.es_plantilla(archivo.ruta):
            return _analizar_catalogos(con, archivo)
        res = excel_cortes.leer(archivo.ruta, mapeo)
    except Exception as e:  # archivo dañado, protegido o que no es .xlsx
        archivo.problema = f"No se pudo abrir el archivo: {e}"
        return archivo

    if res.hojas or res.es_plantilla:
        archivo.tipo, archivo.cortes = CORTES, res
        _apartar_cerrados(con, res)
        archivo.existentes = sum(
            guardar.existe_corte(con, c.sucursal, c.turno, c.fecha.isoformat()) for c in res.cortes)
        if res.es_plantilla:
            if res.version_plantilla != VERSION_PLANTILLA:
                archivo.problema = (
                    f"El archivo no coincide con la versión de la plantilla oficial "
                    f"(trae la {res.version_plantilla or 'sin versión'}; se espera la {VERSION_PLANTILLA}). "
                    "Descargue la plantilla de nuevo.")
            elif res.errores:
                e = res.errores[0]
                archivo.problema = (f"Error de importación en la fila {e.fila} (hoja {e.hoja}): "
                                    f"{e.mensaje[0].lower()}{e.mensaje[1:]} No se modificó ningún registro.")
        return archivo

    try:
        concentrado = excel_concentrado.leer(archivo.ruta)
    except Exception as e:
        archivo.problema = f"No se pudo leer el archivo: {e}"
        return archivo
    if concentrado.ventas:
        archivo.tipo, archivo.concentrado = CONCENTRADO, concentrado
        _quitar_meses_cerrados(con, concentrado)
    else:
        archivo.problema = MSG_FORMATO
    return archivo


def _analizar_catalogos(con, archivo: Archivo) -> Archivo:
    """Plantilla de catálogos: cualquier error rechaza el archivo completo."""
    archivo.tipo = CATALOGOS
    try:
        res = excel_catalogos.leer(con, archivo.ruta)
    except Exception as e:
        archivo.problema = f"No se pudo leer el archivo: {e}"
        return archivo
    archivo.catalogos = res
    if res.problema:
        archivo.problema = res.problema
    elif res.errores:
        e = res.errores[0]
        archivo.problema = (f"Error de importación en la fila {e.fila} (hoja {e.hoja}): "
                            f"{e.mensaje[0].lower()}{e.mensaje[1:]} No se modificó ningún registro.")
    elif not res.filas:
        archivo.problema = "La plantilla de catálogos no tiene ningún registro."
    return archivo


def _apartar_cerrados(con, res: excel_cortes.Resultado) -> None:
    """RF-09: los cortes con fecha de un ejercicio cerrado pasan a la lista de errores."""
    ultimo = cierres.ultimo_cierre(con)
    if ultimo is None:
        return
    abiertos = []
    for c in res.cortes:
        if c.fecha <= ultimo:
            res.errores.append(excel_cortes.ErrorFila(
                c.hoja, c.fila, cierres.msg_fecha_cerrada(ultimo), c.sucursal, c.turno))
        else:
            abiertos.append(c)
    res.cortes = abiertos


def _quitar_meses_cerrados(con, res: excel_concentrado.Resultado) -> None:
    """RF-09: los meses ya cerrados del concentrado no se importan (se avisa cuántos)."""
    antes = len(res.ventas) + len(res.utilidades)
    res.ventas = [v for v in res.ventas if not cierres.mes_cerrado(con, v.anio, v.mes)]
    res.utilidades = [u for u in res.utilidades if not cierres.mes_cerrado(con, u.anio, u.mes)]
    quitados = antes - len(res.ventas) - len(res.utilidades)
    if quitados:
        res.avisos.append(f"Se omitieron {quitados} datos de meses que pertenecen a un ejercicio "
                          "cerrado.")


def importar(con, archivos: list[Archivo], reemplazar: bool,
             progreso: Callable[[int, int], None] | None = None) -> Resumen:
    """Guarda todos los archivos aceptados en una sola transacción (BEGIN…COMMIT/ROLLBACK).

    progreso(hechos, total) recibe cuántos registros van, para la barra de progreso.
    """
    resumen = Resumen()
    por_guardar = sum(a.validos for a in archivos if not a.rechazado)
    hechos = 0

    def avance(n: int) -> None:
        if progreso:
            progreso(hechos + n, por_guardar)

    # Los catálogos van primero: los cortes de los demás archivos pueden usar sus sucursales.
    archivos = sorted(archivos, key=lambda a: a.tipo != CATALOGOS)
    with con:
        for a in archivos:
            if a.rechazado:
                resumen.rechazados.append(a.nombre)
                continue
            if a.catalogos:
                conteos = excel_catalogos.guardar(con, a.catalogos, a.nombre)
                for hoja, c in conteos.items():
                    total = resumen.catalogos.setdefault(hoja, excel_catalogos.Conteo())
                    total.nuevos += c.nuevos
                    total.cambios += c.cambios
                    total.iguales += c.iguales
            elif a.cortes:
                origen = "IMPORTACION" if a.es_plantilla else "MIGRACION"
                conteo = guardar.insertar_cortes(con, a.cortes.cortes, a.nombre, reemplazar, origen,
                                                 avance)
                resumen.nuevos += conteo.nuevos
                resumen.reemplazados += conteo.reemplazados
                resumen.omitidos += conteo.omitidos
                resumen.con_error += len(a.errores)
            elif a.concentrado:
                ventas, utilidades = guardar.insertar_concentrado(con, a.concentrado, a.nombre)
                resumen.mensuales += ventas + utilidades
            hechos += a.validos
            avance(0)
    return resumen


def exportar_errores(archivos: list[Archivo], salida: Path | str) -> Path:
    libro = openpyxl.Workbook()
    hoja = libro.active
    hoja.title = "Errores"
    hoja.append(["Archivo", "Hoja", "Fila", "Sucursal", "Turno", "Error"])
    for celda in hoja[1]:
        celda.font = Font(bold=True)
    for a in archivos:
        if a.problema and not a.errores:
            hoja.append([a.nombre, "", "", "", "", a.problema])
        for e in a.errores:
            hoja.append([a.nombre, e.hoja, e.fila, e.sucursal, e.turno, e.mensaje])
    for letra, ancho in zip("ABCDEF", (28, 10, 8, 14, 12, 60)):
        hoja.column_dimensions[letra].width = ancho
    salida = Path(salida)
    libro.save(salida)
    return salida
