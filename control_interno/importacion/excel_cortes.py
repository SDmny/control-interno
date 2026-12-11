"""Lector del libro "Cortes Sucursales": una hoja por mes, un bloque de columnas por turno.

Fila 3 de cada hoja (encabezados):
    A: mes ("Agosto 2026.")  |  luego, por cada turno:
    "<clave?> <Sucursal> Matutino|Vespertino" (= venta del turno), "Efectivo Retirado",
    "Tarjeta Sant" | "Pago con Tarjeta", ["Vale Dif"], "Salidas, Gastos o Caducados ",
    ["Diferencia en corte"]
Columna A, filas 4..: fechas. La fila "Total" termina los datos.
Se leen los valores calculados (data_only), así que "=254+75" llega como 329.
"""
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import openpyxl

from .comun import TURNOS, centavos, como_fecha, normalizar

FILA_ENCABEZADOS = 3
FILA_DATOS = 4

_INICIO_BLOQUE = re.compile(r"^(?:(\d+)\s+)?(.+?)\s+(matutino|vespertino)$")

_CAMPOS = {
    "efectivo retirado": "efectivo",
    "efvo retirado": "efectivo",
    "tarjeta sant": "tarjeta",
    "pago con tarjeta": "tarjeta",
    "tarjeta": "tarjeta",
    "transferencia": "transferencia",
    "vale dif": "vale",
    "salidas, gastos o caducados": "salidas",
    "diferencia en corte": "diferencia_excel",
}


@dataclass
class Bloque:
    sucursal: str
    clave: str | None
    turno: str
    col_venta: int
    columnas: dict[str, int] = field(default_factory=dict)  # campo -> columna


@dataclass
class CorteLeido:
    hoja: str
    fila: int
    fecha: date
    sucursal: str
    clave: str | None
    turno: str
    ventas: int = 0
    efectivo: int = 0
    tarjeta: int = 0
    transferencia: int = 0
    vale: int = 0
    salidas: int = 0
    diferencia_excel: int | None = None

    @property
    def diferencia(self) -> int:
        return self.efectivo + self.tarjeta + self.transferencia + self.vale + self.salidas - self.ventas

    @property
    def vacio(self) -> bool:
        return not any((self.ventas, self.efectivo, self.tarjeta, self.transferencia,
                        self.vale, self.salidas))


@dataclass
class Resultado:
    cortes: list[CorteLeido] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)


def detectar_bloques(fila_encabezados) -> list[Bloque]:
    bloques: list[Bloque] = []
    actual: Bloque | None = None
    for celda in fila_encabezados:
        texto = normalizar(celda.value)
        if not texto or texto.startswith("="):
            actual = None if texto.startswith("=") else actual
            continue
        m = _INICIO_BLOQUE.match(texto)
        if m:
            clave, nombre, turno = m.groups()
            # Conserva el nombre como viene en el Excel ("Suc 1", "CD").
            original = str(celda.value).strip()
            nombre_original = re.sub(r"(?i)\s+(matutino|vespertino)$", "", original)
            if clave:
                nombre_original = nombre_original[len(clave):].strip()
            actual = Bloque(nombre_original, clave, TURNOS[turno], celda.column)
            bloques.append(actual)
        elif actual and texto in _CAMPOS:
            actual.columnas.setdefault(_CAMPOS[texto], celda.column)
        else:
            actual = None  # columnas de resumen (Total a depositar, Día, ...)
    return bloques


def leer(ruta: Path | str) -> Resultado:
    libro = openpyxl.load_workbook(ruta, data_only=True, read_only=False)
    res = Resultado()
    for hoja in libro.worksheets:
        bloques = detectar_bloques(hoja[FILA_ENCABEZADOS])
        if not bloques:
            res.avisos.append(f"Hoja {hoja.title}: no se encontraron columnas de turnos; se omitió.")
            continue
        for fila in range(FILA_DATOS, hoja.max_row + 1):
            etiqueta = hoja.cell(fila, 1).value
            if normalizar(etiqueta) == "total":
                break
            fecha = como_fecha(etiqueta)
            if fecha is None:
                continue
            for b in bloques:
                try:
                    corte = CorteLeido(
                        hoja=hoja.title, fila=fila, fecha=fecha, sucursal=b.sucursal,
                        clave=b.clave, turno=b.turno,
                        ventas=centavos(hoja.cell(fila, b.col_venta).value),
                    )
                    for campo, col in b.columnas.items():
                        valor = hoja.cell(fila, col).value
                        if campo == "diferencia_excel":
                            corte.diferencia_excel = None if valor is None else centavos(valor)
                        else:
                            setattr(corte, campo, centavos(valor))
                except ValueError as e:
                    res.avisos.append(f"Hoja {hoja.title}, fila {fila}, {b.sucursal} {b.turno}: {e}")
                    continue
                if not corte.vacio:
                    res.cortes.append(corte)
    return res
