"""Lector del "Concentrado de ventas anual".

Toma dos tablas de la hoja:
  * "Ventas por turno Ejercicio AAAA": filas "Suc 1 Mat", "CD", ...; columnas Ene..Dic.
  * "Utilidad neta Acumulada AAAA": filas por sucursal; columnas Ene..Dic.
La tabla "Ventas por sucursal" y la de porcentajes son fórmulas: el programa las calcula.
El encabezado de meses viene partido en dos (Ene-Jun | Sucursal | Jul-Dic).
"""
import re
from dataclasses import dataclass, field
from pathlib import Path

import openpyxl

from .comun import MESES, TURNOS, centavos, normalizar


@dataclass
class VentaMensual:
    anio: int
    mes: int
    sucursal: str
    turno: str | None
    ventas: int


@dataclass
class UtilidadMensual:
    anio: int
    mes: int
    sucursal: str
    utilidad: int


@dataclass
class Resultado:
    ventas: list[VentaMensual] = field(default_factory=list)
    utilidades: list[UtilidadMensual] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)


def separar_turno(etiqueta: str) -> tuple[str, str | None]:
    """'Suc 1 Mat' -> ('Suc 1', 'Matutino'); 'CD' -> ('CD', None)."""
    partes = str(etiqueta).strip().rsplit(" ", 1)
    if len(partes) == 2 and normalizar(partes[1]) in TURNOS:
        return partes[0], TURNOS[normalizar(partes[1])]
    return str(etiqueta).strip(), None


def _anio(texto: str) -> int | None:
    m = re.search(r"(20\d\d)", texto)
    return int(m.group(1)) if m else None


def _columnas_meses(fila) -> dict[int, int]:
    """columna -> número de mes, a partir de la fila de encabezados."""
    salida = {}
    for celda in fila:
        mes = MESES.get(normalizar(celda.value)[:3]) if celda.value else None
        if mes and normalizar(celda.value) not in ("sucursal",):
            salida[celda.column] = mes
    return salida


def _leer_tabla(hoja, fila_titulo: int):
    """Regresa (columnas_meses, filas) de la tabla que empieza bajo fila_titulo."""
    fila_enc = fila_titulo + 1
    cols = _columnas_meses(hoja[fila_enc])
    filas = []
    for f in range(fila_enc + 1, hoja.max_row + 1):
        etiqueta = hoja.cell(f, 1).value
        if etiqueta is None or normalizar(etiqueta) == "total":
            break
        filas.append((f, str(etiqueta).strip()))
    return cols, filas


def leer(ruta: Path | str) -> Resultado:
    libro = openpyxl.load_workbook(ruta, data_only=True)
    hoja = libro.worksheets[0]
    res = Resultado()
    for f in range(1, hoja.max_row + 1):
        titulo = normalizar(hoja.cell(f, 1).value)
        if titulo.startswith("ventas por turno"):
            anio = _anio(titulo)
            cols, filas = _leer_tabla(hoja, f)
            for fila, etiqueta in filas:
                sucursal, turno = separar_turno(etiqueta)
                for col, mes in cols.items():
                    valor = hoja.cell(fila, col).value
                    if valor in (None, ""):
                        continue
                    res.ventas.append(VentaMensual(anio, mes, sucursal, turno, centavos(valor)))
        elif titulo.startswith("utilidad neta"):
            anio = _anio(titulo)
            cols, filas = _leer_tabla(hoja, f)
            for fila, etiqueta in filas:
                # En esta tabla las etiquetas traen "Mat"/"Ves" por copia, pero es por sucursal.
                sucursal, _ = separar_turno(etiqueta)
                for col, mes in cols.items():
                    valor = hoja.cell(fila, col).value
                    if valor in (None, ""):
                        continue
                    res.utilidades.append(UtilidadMensual(anio, mes, sucursal, centavos(valor)))
    if not res.ventas:
        res.avisos.append("No se encontró la tabla 'Ventas por turno'.")
    return res
