"""RF-04 a RF-07: reglas de empresa, sucursales, turnos y cajeros."""
import pytest

from control_interno.repos import cajeros, empresa, sucursales, turnos
from control_interno.servicios.catalogos import limpiar_nombre, normalizar_rfc


def _corte(con, id_suc, id_tur, fecha="2026-08-01", id_cajero=None):
    con.execute("INSERT INTO registro_diario (id_sucursal, id_turno, fecha, id_cajero, total_ventas) "
                "VALUES (?, ?, ?, ?, 100)", (id_suc, id_tur, fecha, id_cajero))


# --- servicios -----------------------------------------------------------------
def test_limpiar_nombre():
    assert limpiar_nombre("  Suc   1 ") == "Suc 1"
    assert limpiar_nombre(None) == ""


@pytest.mark.parametrize("rfc,esperado", [
    ("abc123456xy9", "ABC123456XY9"),       # moral, 12
    ("GOLA-800101-AB1", "GOLA800101AB1"),   # física, 13, con guiones
    ("", None), (None, None),
])
def test_rfc_valido(rfc, esperado):
    assert normalizar_rfc(rfc) == esperado


@pytest.mark.parametrize("rfc", ["ABC12345", "ABCDE123456XY9", "123456789012", "ABC12345XXY9"])
def test_rfc_invalido(rfc):
    with pytest.raises(ValueError, match="RFC"):
        normalizar_rfc(rfc)


# --- RF-04 empresa ---------------------------------------------------------------
def test_empresa_nombre_obligatorio(con):
    with pytest.raises(ValueError, match="nombre de empresa válido"):
        empresa.guardar(con, "   ")


def test_empresa_guarda_rfc_y_logo(con):
    empresa.guardar(con, " Farmacia  X ", "abc123456xy9", "  ")
    e = empresa.obtener(con)
    assert (e["nombre"], e["rfc"], e["domicilio"]) == ("Farmacia X", "ABC123456XY9", None)
    empresa.guardar_logotipo(con, b"png")
    assert empresa.obtener(con)["logotipo"] == b"png"
    empresa.guardar_logotipo(con, None)
    assert empresa.obtener(con)["logotipo"] is None


def test_logo_sin_empresa(con):
    with pytest.raises(ValueError):
        empresa.guardar_logotipo(con, b"x")


# --- RF-05 sucursales ------------------------------------------------------------
def test_sucursal_crear_editar_y_clave_unica(con):
    empresa.guardar(con, "E")
    cd = sucursales.crear(con, "CD", clave="100")
    s1 = sucursales.crear(con, "Suc 1", "Centro", "101")
    with pytest.raises(ValueError, match="clave"):
        sucursales.crear(con, "Suc 2", clave="100")
    with pytest.raises(ValueError, match="nombre"):
        sucursales.actualizar(con, s1, "cd")
    sucursales.actualizar(con, s1, "Sucursal 1", "", "")
    s = sucursales.obtener(con, s1)
    assert (s["nombre"], s["direccion"], s["clave"]) == ("Sucursal 1", None, None)
    sucursales.actualizar(con, cd, "CD", None, "100")  # guardar sin cambios no choca consigo misma


def test_sucursal_inactiva_no_se_lista(con):
    empresa.guardar(con, "E")
    a = sucursales.crear(con, "A")
    sucursales.crear(con, "B")
    sucursales.cambiar_estado(con, a, False)
    assert [s["nombre"] for s in sucursales.listar(con)] == ["B"]
    assert len(sucursales.listar(con, solo_activas=False)) == 2


def test_sucursal_con_cortes_no_se_elimina(con):
    empresa.guardar(con, "E")
    s = sucursales.crear(con, "A")
    t = turnos.crear(con, s, "Matutino")
    _corte(con, s, t)
    with pytest.raises(ValueError, match="Puede marcarla como Inactiva"):
        sucursales.eliminar(con, s)


def test_sucursal_sin_cortes_se_elimina_con_sus_turnos(con):
    empresa.guardar(con, "E")
    s = sucursales.crear(con, "A")
    turnos.crear(con, s, "Matutino")
    c = cajeros.crear(con, "Ana", s)
    sucursales.eliminar(con, s)
    assert sucursales.obtener(con, s) is None
    assert turnos.listar(con) == []
    assert cajeros.obtener(con, c)["id_sucursal_preferida"] is None


def test_resumen_de_sucursales(con):
    empresa.guardar(con, "E")
    s = sucursales.crear(con, "A")
    t = turnos.crear(con, s, "Vespertino")
    turnos.crear(con, s, "Matutino")
    _corte(con, s, t)
    fila = sucursales.listar_con_resumen(con)[0]
    # en el orden en que se dieron de alta
    assert (fila["turnos"], fila["cortes"]) == ("Vespertino, Matutino", 1)


# --- RF-06 turnos ----------------------------------------------------------------
def test_turno_duplicado_en_la_misma_sucursal(con):
    empresa.guardar(con, "E")
    a, b = sucursales.crear(con, "A"), sucursales.crear(con, "B")
    turnos.crear(con, a, "Matutino")
    turnos.crear(con, b, "Matutino")  # en otra sucursal sí se puede
    with pytest.raises(ValueError, match="Ya existe un turno"):
        turnos.crear(con, a, " matutino ")


def test_turno_en_varias_sucursales(con):
    empresa.guardar(con, "E")
    ids = [sucursales.crear(con, n) for n in ("CD", "Suc 1", "Suc 2")]
    turnos.crear(con, ids[0], "Matutino")
    assert turnos.crear_en_varias(con, ids, "Matutino") == 2
    assert [t["sucursal"] for t in turnos.listar(con)] == ["CD", "Suc 1", "Suc 2"]
    assert len(turnos.listar(con, ids[1])) == 1


def test_turno_renombrar_estado_y_eliminar(con):
    empresa.guardar(con, "E")
    s = sucursales.crear(con, "A")
    m = turnos.crear(con, s, "Matutino")
    v = turnos.crear(con, s, "Vespertino")
    with pytest.raises(ValueError, match="Ya existe"):
        turnos.renombrar(con, v, "Matutino")
    turnos.renombrar(con, v, "Tarde")
    turnos.cambiar_estado(con, v, False)
    assert [t["nombre_turno"] for t in turnos.listar(con, s, solo_activos=True)] == ["Matutino"]
    _corte(con, s, m)
    with pytest.raises(ValueError, match="Inactivo"):
        turnos.eliminar(con, m)
    turnos.eliminar(con, v)
    assert turnos.obtener(con, v) is None


def test_turnos_de_sucursal_inactiva_no_salen_como_activos(con):
    empresa.guardar(con, "E")
    s = sucursales.crear(con, "A")
    turnos.crear(con, s, "Matutino")
    sucursales.cambiar_estado(con, s, False)
    assert turnos.listar(con, solo_activos=True) == []


# --- RF-07 cajeros ---------------------------------------------------------------
def test_cajero_editar_y_listar(con):
    empresa.guardar(con, "E")
    s = sucursales.crear(con, "Suc 2")
    a = cajeros.crear(con, "Ana López")
    cajeros.crear(con, "Juan Pérez")
    cajeros.actualizar(con, a, "Ana  López Ruiz", s)
    filas = cajeros.listar(con, "lóp")
    assert [(f["nombre"], f["sucursal"]) for f in filas] == [("Ana López Ruiz", "Suc 2")]
    with pytest.raises(ValueError, match="Ya existe"):
        cajeros.actualizar(con, a, "juan pérez", None)


def test_cajero_con_cortes_no_se_elimina(con):
    empresa.guardar(con, "E")
    s = sucursales.crear(con, "A")
    t = turnos.crear(con, s, "Matutino")
    a = cajeros.crear(con, "Ana")
    b = cajeros.crear(con, "Luis")
    _corte(con, s, t, id_cajero=a)
    with pytest.raises(ValueError, match="Inactivo"):
        cajeros.eliminar(con, a)
    cajeros.eliminar(con, b)
    assert [c["nombre"] for c in cajeros.listar(con)] == ["Ana"]
    cajeros.cambiar_estado(con, a, False)
    assert cajeros.listar(con, solo_activos=True) == []
