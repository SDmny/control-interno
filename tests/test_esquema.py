import sqlite3

import pytest

from control_interno.db import migrar, version_esquema
from control_interno.repos import empresa, sucursales


def test_migrar_deja_version_y_es_idempotente(con):
    v = version_esquema(con)
    assert v >= 1
    assert migrar(con) == v


def test_solo_una_empresa(con):
    empresa.guardar(con, "Mi empresa")
    empresa.guardar(con, "Otro nombre")  # actualiza, no crea otra
    assert con.execute("SELECT COUNT(*) FROM empresa").fetchone()[0] == 1
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("INSERT INTO empresa (id_empresa, nombre) VALUES (2, 'X')")


def test_sucursal_no_duplicada(con):
    empresa.guardar(con, "Mi empresa")
    sucursales.crear(con, "Centro")
    with pytest.raises(ValueError, match="Ya existe"):
        sucursales.crear(con, "centro")
    # y la base también lo impide aunque se salte el repo
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("INSERT INTO sucursal (nombre) VALUES ('CENTRO')")


def test_turno_unico_por_sucursal(con):
    empresa.guardar(con, "Mi empresa")
    s = sucursales.crear(con, "Centro")
    con.execute("INSERT INTO turno (id_sucursal, nombre_turno) VALUES (?, 'Caja 1')", (s,))
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("INSERT INTO turno (id_sucursal, nombre_turno) VALUES (?, 'Caja 1')", (s,))


def test_llaves_foraneas_activas(con):
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("INSERT INTO turno (id_sucursal, nombre_turno) VALUES (999, 'X')")


def test_bitacora_inmutable(con):
    con.execute("INSERT INTO bitacora (accion) VALUES ('prueba')")
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("UPDATE bitacora SET accion = 'otra'")
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("DELETE FROM bitacora")
