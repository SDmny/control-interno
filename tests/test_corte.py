import pytest

from control_interno.servicios.corte import (
    EstadoCorte, calcular_diferencia, estado, genera_faltante,
)
from control_interno.servicios.dinero import a_centavos, formato_mxn


def test_diferencia():
    # (1000 + 500 + 50) - 1600 = -50  -> faltante de 50 centavos
    d = calcular_diferencia(1000, 500, 50, 1600)
    assert d == -50
    assert estado(d) is EstadoCorte.FALTANTE
    assert estado(0) is EstadoCorte.CUADRA
    assert estado(10) is EstadoCorte.SOBRANTE


def test_montos_negativos():
    with pytest.raises(ValueError):
        calcular_diferencia(-1, 0, 0, 0)


def test_umbral_faltante():
    assert genera_faltante(-100, 100)
    assert not genera_faltante(-99, 100)


def test_dinero():
    assert a_centavos("$1,234.5") == 123450
    assert a_centavos("0.005") == 1
    assert formato_mxn(123450) == "$ 1,234.50"
    assert formato_mxn(-500) == "-$ 5.00"
    with pytest.raises(ValueError):
        a_centavos("abc")
