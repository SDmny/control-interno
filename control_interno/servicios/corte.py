"""Reglas del corte diario (RF-11 a RF-13, RF-19)."""
from enum import Enum


class EstadoCorte(Enum):
    CUADRA = "cuadra"
    FALTANTE = "faltante"
    SOBRANTE = "sobrante"


def calcular_diferencia(*, ventas: int, efectivo: int = 0, tarjeta: int = 0,
                        transferencia: int = 0, vale: int = 0, salidas: int = 0) -> int:
    """Diferencia = (efectivo + tarjeta + transferencia + vale + salidas) - ventas. En centavos.

    Es la misma fórmula de la columna "Diferencia en corte" del Excel actual
    y de la columna generada diferencia_corte en registro_diario.
    """
    for valor in (ventas, efectivo, tarjeta, transferencia):
        if valor < 0:
            raise ValueError("Ingrese un importe válido igual o mayor a cero.")
    return efectivo + tarjeta + transferencia + vale + salidas - ventas


def estado(diferencia: int) -> EstadoCorte:
    if diferencia < 0:
        return EstadoCorte.FALTANTE
    if diferencia > 0:
        return EstadoCorte.SOBRANTE
    return EstadoCorte.CUADRA


def genera_faltante(diferencia: int, umbral: int) -> bool:
    """RF-19: |diferencia| >= umbral crea una incidencia en Faltantes de Caja."""
    return abs(diferencia) >= umbral
