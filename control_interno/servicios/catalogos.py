"""Reglas de los catálogos (RF-04 a RF-07). Sin Qt ni SQL."""
import re

_RFC = re.compile(r"^[A-ZÑ&]{3,4}\d{6}[A-Z0-9]{3}$")


def limpiar_nombre(texto: str | None) -> str:
    """Quita espacios de más: '  Suc   1 ' -> 'Suc 1'."""
    return " ".join((texto or "").split())


def exigir_nombre(texto: str | None, mensaje: str) -> str:
    nombre = limpiar_nombre(texto)
    if not nombre:
        raise ValueError(mensaje)
    return nombre


def normalizar_rfc(rfc: str | None) -> str | None:
    """RFC en mayúsculas o None si viene vacío. 12 caracteres (moral) o 13 (física)."""
    rfc = (rfc or "").strip().upper().replace(" ", "").replace("-", "")
    if not rfc:
        return None
    if len(rfc) not in (12, 13) or not _RFC.match(rfc):
        raise ValueError("El RFC no es válido. Debe tener 12 caracteres (persona moral) "
                         "o 13 (persona física), por ejemplo ABC123456XY9.")
    return rfc


def texto_opcional(texto: str | None) -> str | None:
    texto = (texto or "").strip()
    return texto or None
