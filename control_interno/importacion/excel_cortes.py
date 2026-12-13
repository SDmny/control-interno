"""Lector del libro "Cortes Sucursales": una hoja por mes, un bloque de columnas por turno.

Fila 3 de cada hoja (encabezados):
    A: mes ("Agosto 2026.")  |  luego, por cada turno:
    "<clave?> <Sucursal> Matutino|Vespertino" (= venta del turno), "Efectivo Retirado",
    "Tarjeta Sant" | "Pago con Tarjeta", ["Vale Dif"], "Salidas, Gastos o Caducados ",
    ["Diferencia en corte"]
Columna A, filas 4..: fechas. La fila "Total" termina los datos.
Se leen los valores calculados (data_only), así que "=254+75" llega como 329.

El mismo lector sirve para la plantilla oficial que exporta el programa (RF-32): esa trae
además la hoja "Instrucciones" con la versión.

Los encabezados que no reconoce se reportan en Resultado.no_reconocidas; el contador puede
asignarles un campo (mapeo, RF-33) y ese mapeo llega aquí como `mapeo`.
"""
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import openpyxl

from .comun import HOJA_INSTRUCCIONES, TURNOS, centavos, como_fecha, normalizar

FILA_ENCABEZADOS = 3
FILA_DATOS = 4

_INICIO_BLOQUE = re.compile(r"^(?:(\d+)\s+)?(.+?)\s+(matutino|vespertino)$")

IGNORAR = "ignorar"

# Campos a los que se puede asignar una columna (mapeo). Clave -> texto para el contador.
CAMPOS_MAPEO = {
    "efectivo": "Efectivo",
    "tarjeta": "Tarjeta",
    "transferencia": "Transferencia",
    "vale": "Vale / diferencia",
    "salidas": "Salidas, gastos o caducados",
    "diferencia_excel": "Diferencia en corte (solo para comprobar)",
    IGNORAR: "No importar esta columna",
}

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

# Columnas de resumen al final de la hoja: el programa las calcula, no se importan.
_RESUMEN = {"total a depositar", "efvo recibido", "efectivo recibido", "dia"}

# Montos que la base no acepta negativos (las salidas y el vale sí pueden serlo).
_NO_NEGATIVOS = {
    "ventas": "La venta no puede ser negativa.",
    "efectivo": "El efectivo no puede ser negativo.",
    "tarjeta": "La tarjeta no puede ser negativa.",
    "transferencia": "La transferencia no puede ser negativa.",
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
class ErrorFila:
    hoja: str
    fila: int
    mensaje: str
    sucursal: str = ""
    turno: str = ""

    @property
    def texto(self) -> str:
        donde = f" ({self.sucursal} {self.turno})" if self.sucursal else ""
        return f"Hoja {self.hoja}, fila {self.fila}{donde}: {self.mensaje}"


@dataclass
class Resultado:
    cortes: list[CorteLeido] = field(default_factory=list)
    errores: list[ErrorFila] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    no_reconocidas: list[str] = field(default_factory=list)  # encabezados sin campo
    hojas: int = 0                   # hojas con columnas de turnos
    version_plantilla: str | None = None  # solo si trae la hoja "Instrucciones"

    @property
    def es_plantilla(self) -> bool:
        return self.version_plantilla is not None


def detectar_bloques(fila_encabezados, mapeo: dict[str, str] | None = None,
                     no_reconocidas: list[str] | None = None) -> list[Bloque]:
    """Arma los bloques de columnas de cada turno a partir de la fila de encabezados.

    mapeo: encabezado normalizado -> campo (o "ignorar"), guardado por el contador.
    no_reconocidas: si se pasa, ahí se agregan los encabezados que no se pudieron asignar.
    """
    mapeo = mapeo or {}
    bloques: list[Bloque] = []
    actual: Bloque | None = None
    for celda in fila_encabezados:
        if celda.column == 1:  # columna A: el mes ("Agosto 2026.") y luego las fechas
            continue
        texto = normalizar(celda.value)
        if not texto or texto.startswith("="):
            actual = None if texto.startswith("=") else actual
            continue
        m = _INICIO_BLOQUE.match(texto)
        campo = mapeo.get(texto) or _CAMPOS.get(texto)
        if m:
            clave, nombre, turno = m.groups()
            # Conserva el nombre como viene en el Excel ("Suc 1", "CD").
            original = str(celda.value).strip()
            nombre_original = re.sub(r"(?i)\s+(matutino|vespertino)$", "", original)
            if clave:
                nombre_original = nombre_original[len(clave):].strip()
            actual = Bloque(nombre_original, clave, TURNOS[turno], celda.column)
            bloques.append(actual)
        elif campo == IGNORAR:
            continue
        elif actual and campo:
            actual.columnas.setdefault(campo, celda.column)
        else:
            # Columnas de resumen (Total a depositar, Día, ...) o algo que no conocemos.
            if (no_reconocidas is not None and texto not in _RESUMEN and texto not in _CAMPOS
                    and str(celda.value).strip() not in no_reconocidas):
                no_reconocidas.append(str(celda.value).strip())
            actual = None
    return bloques


def _leer_instrucciones(hoja) -> str:
    """La versión está junto a la etiqueta "Versión de plantilla"."""
    for fila in hoja.iter_rows(min_row=1, max_row=10, max_col=2):
        if normalizar(fila[0].value) == "version de plantilla":
            return str(fila[1].value or "").strip()
    return ""


def leer(ruta: Path | str, mapeo: dict[str, str] | None = None) -> Resultado:
    libro = openpyxl.load_workbook(ruta, data_only=True, read_only=False)
    res = Resultado()
    for hoja in libro.worksheets:
        if hoja.title == HOJA_INSTRUCCIONES:
            res.version_plantilla = _leer_instrucciones(hoja)
            continue
        bloques = detectar_bloques(hoja[FILA_ENCABEZADOS], mapeo, res.no_reconocidas)
        if not bloques:
            res.avisos.append(f"Hoja {hoja.title}: no se encontraron columnas de turnos; se omitió.")
            continue
        res.hojas += 1
        for fila in range(FILA_DATOS, hoja.max_row + 1):
            etiqueta = hoja.cell(fila, 1).value
            if normalizar(etiqueta) == "total":
                break
            fecha = como_fecha(etiqueta)
            if fecha is None:
                con_datos = any(hoja.cell(fila, c).value not in (None, "")
                                for b in bloques for c in [b.col_venta, *b.columnas.values()])
                if con_datos:
                    res.errores.append(ErrorFila(hoja.title, fila, "Formato de fecha no válido."))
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
                            corte.diferencia_excel = None if valor in (None, "") else centavos(valor)
                        else:
                            setattr(corte, campo, centavos(valor))
                    for campo, mensaje in _NO_NEGATIVOS.items():
                        if getattr(corte, campo) < 0:
                            raise ValueError(mensaje)
                except ValueError as e:
                    res.errores.append(ErrorFila(hoja.title, fila, str(e), b.sucursal, b.turno))
                    continue
                if not corte.vacio:
                    res.cortes.append(corte)
    return res
