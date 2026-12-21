import re
import unicodedata
from datetime import date, datetime

from control_interno.servicios.dinero import a_centavos

MESES = {
    "ene": 1, "feb": 2, "mar": 3, "mzo": 3, "abr": 4, "may": 5, "jun": 6,
    "jul": 7, "ago": 8, "sep": 9, "oct": 10, "nov": 11, "dic": 12,
}

# Plantilla oficial (RF-32): los libros que exporta el programa traen esta hoja con la versión.
HOJA_INSTRUCCIONES = "Instrucciones"
VERSION_PLANTILLA = "1"

# "Matutino" / "Mat" / "Vespertino" / "Ves" -> nombre del turno en el programa
TURNOS = {"mat": "Matutino", "matutino": "Matutino", "ves": "Vespertino", "vespertino": "Vespertino"}


def normalizar(texto) -> str:
    """Minúsculas, sin acentos ni espacios dobles. Para comparar encabezados."""
    if texto is None:
        return ""
    t = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", t).strip().lower()


def leer_instrucciones(hoja) -> dict[str, str]:
    """Hoja "Instrucciones": etiqueta normalizada (columna A) -> valor (columna B), filas 1 a 10.

    Ej. {"version de plantilla": "1", "tipo de plantilla": "Catálogos"}.
    """
    datos = {}
    for etiqueta, valor in hoja.iter_rows(min_row=1, max_row=10, max_col=2, values_only=True):
        if etiqueta and valor is not None:
            datos[normalizar(etiqueta)] = str(valor).strip()
    return datos


def centavos(valor) -> int:
    """Celda (número, None o vacío) -> centavos."""
    if valor is None or valor == "":
        return 0
    if isinstance(valor, str) and valor.startswith("="):
        raise ValueError("La fórmula no tiene valor calculado; abre y guarda el archivo en Excel.")
    return a_centavos(str(valor))


def como_fecha(valor) -> date | None:
    """Celda -> fecha. Acepta fechas de Excel y texto "dd/mm/aaaa" o "aaaa-mm-dd"."""
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    if isinstance(valor, str):
        for formato in ("%d/%m/%Y", "%Y-%m-%d"):
            try:
                return datetime.strptime(valor.strip(), formato).date()
            except ValueError:
                pass
    return None
