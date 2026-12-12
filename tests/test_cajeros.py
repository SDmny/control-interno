import sqlite3

import pytest

from control_interno.repos import cajeros, empresa, sucursales


def test_buscar_prioriza_sucursal(con):
    empresa.guardar(con, "Prueba")
    s1 = sucursales.crear(con, "Suc 1")
    s2 = sucursales.crear(con, "Suc 2")
    cajeros.crear(con, "Ana López", s2)
    cajeros.crear(con, "Mariana Ruiz", s1)
    cajeros.crear(con, "Juan Pérez")
    nombres = [f["nombre"] for f in cajeros.buscar(con, "ana", s1)]
    assert nombres == ["Mariana Ruiz", "Ana López"]
    nombres = [f["nombre"] for f in cajeros.buscar(con, "ana", s2)]
    assert nombres == ["Ana López", "Mariana Ruiz"]
    assert [f["nombre"] for f in cajeros.buscar(con, "pér")] == ["Juan Pérez"]


def test_obtener_o_crear(con):
    a = cajeros.obtener_o_crear(con, "  Luis   Mora ")
    assert cajeros.obtener_o_crear(con, "Luis Mora") == a
    with pytest.raises(sqlite3.IntegrityError):
        cajeros.crear(con, "luis mora")
    with pytest.raises(ValueError):
        cajeros.crear(con, "   ")


def test_inactivos_no_salen(con):
    a = cajeros.crear(con, "Rosa")
    cajeros.cambiar_estado(con, a, False)
    assert cajeros.buscar(con, "ros") == []
