"""Reglas del corte diario (RF-11 a RF-13, RF-19)."""
from enum import Enum


class EstadoCorte(Enum):
    CUADRA = "cuadra"
    FALTANTE = "faltante"
    SOBRANTE = "sobrante"


def calcular_diferencia(efectivo: int, transferencia: int, salida_adicional: int,
                        ventas: int) -> int:
    """Diferencia = (efectivo + transferencia + salida adicional) - ventas. Todo en centavos."""
    for valor in (efectivo, transferencia, salida_adicional, ventas):
        if valor < 0:
            raise ValueError("Ingrese un importe válido igual o mayor a cero.")
    return (efectivo + transferencia + salida_adicional) - ventas


def estado(diferencia: int) -> EstadoCorte:
    if diferencia < 0:
        return EstadoCorte.FALTANTE
    if diferencia > 0:
        return EstadoCorte.SOBRANTE
    return EstadoCorte.CUADRA


def genera_faltante(diferencia: int, umbral: int) -> bool:
    """RF-19: |diferencia| >= umbral crea una incidencia en Faltantes de Caja."""
    return abs(diferencia) >= umbral
