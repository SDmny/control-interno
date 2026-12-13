"""Bloque D: Faltantes de caja (RF-24 a RF-27) sin pantalla."""
from datetime import date

import pytest

from control_interno.repos import faltantes
from control_interno.repos.faltantes import ATENDIDO, POR_ATENDER, Filtro

from .datos_bloque_d import HOY, cargar

DIC = (date(2026, 12, 1), date(2026, 12, 31))


@pytest.fixture
def b(con):
    return cargar(con)


def _ids(filas):
    return [f["id_registro"] for f in filas]


def test_predeterminado_es_por_atender_del_mes_en_curso(con, b):
    f = faltantes.filtro_predeterminado(HOY)
    assert (f.desde, f.hasta, f.estado) == (*DIC, POR_ATENDER)
    filas = faltantes.listar(con, f)
    ids = b["ids"]
    assert _ids(filas) == [ids["d3"], ids["d4"], ids["d2"]]  # noviembre no sale
    assert faltantes.es_predeterminado(f, HOY)


def test_incidencia_trae_signo_y_responsable(con, b):
    f = faltantes.listar(con, Filtro(*DIC))[0]
    assert (f["fecha"], f["sucursal"], f["turno"], f["cajero"], f["importe"]) == \
        ("2026-12-12", "Suc 1", "Matutino", "Ana López", 1000)  # sobrante positivo


def test_filtros_por_sucursal_y_tipo(con, b):
    ids = b["ids"]
    assert _ids(faltantes.listar(con, Filtro(*DIC, id_sucursal=b["s2"], estado=None))) == [ids["d4"]]
    assert _ids(faltantes.listar(con, Filtro(*DIC, estado=None, tipo="sobrante"))) == [ids["d3"]]
    assert _ids(faltantes.listar(con, Filtro(*DIC, estado=None, tipo="faltante"))) == [ids["d4"], ids["d2"]]


def test_rango_ilogico(con, b):
    with pytest.raises(ValueError, match="^Rango de fechas inválido.$"):
        faltantes.listar(con, Filtro(date(2026, 12, 31), date(2026, 12, 1)))


def test_mensajes_sin_resultados(con):
    assert faltantes.mensaje_vacio(faltantes.filtro_predeterminado(HOY), HOY) == \
        "No hay faltantes por atender registrados en este mes."
    otro = Filtro(date(2026, 1, 1), date(2026, 1, 31))
    assert faltantes.mensaje_vacio(otro, HOY) == \
        "No se encontraron diferencias de caja en el periodo especificado."


def test_resumen(con, b):
    r = faltantes.resumen(faltantes.listar(con, Filtro(*DIC, estado=None)))
    assert r == {"incidencias": 3, "faltante": -1000, "sobrante": 1000, "neto": 0}


def test_cambiar_estado_y_nota_es_reversible(con, b):
    f = faltantes.listar(con, Filtro(*DIC))[0]
    faltantes.actualizar(con, f["id_faltante"], ATENDIDO, "  Se repuso el lunes ")
    g = faltantes.obtener(con, f["id_faltante"])
    assert (g["estado"], g["nota"]) == (ATENDIDO, "Se repuso el lunes")
    assert f["id_faltante"] not in [x["id_faltante"] for x in faltantes.listar(con, Filtro(*DIC))]
    faltantes.actualizar(con, f["id_faltante"], POR_ATENDER, "")
    g = faltantes.obtener(con, f["id_faltante"])
    assert (g["estado"], g["nota"]) == (POR_ATENDER, None)
    acciones = [r[0] for r in con.execute("SELECT accion FROM bitacora")]
    assert acciones == ["ESTADO_FALTANTE", "ESTADO_FALTANTE"]


def test_solo_dos_estados(con, b):
    f = faltantes.listar(con, Filtro(*DIC))[0]
    with pytest.raises(ValueError):
        faltantes.actualizar(con, f["id_faltante"], "CANCELADO", None)
    with pytest.raises(ValueError, match="No se pudo actualizar el estado de la incidencia."):
        faltantes.actualizar(con, 9999, ATENDIDO, None)


def test_cambio_masivo_en_una_transaccion(con, b):
    filas = faltantes.listar(con, Filtro(*DIC))
    ids = [f["id_faltante"] for f in filas]
    assert faltantes.cambiar_estado(con, ids, ATENDIDO) == 3
    assert faltantes.listar(con, Filtro(*DIC)) == []
    # las que ya estaban en ese estado no cuentan
    assert faltantes.cambiar_estado(con, ids[:2] + ids[:1], ATENDIDO) == 0
    assert faltantes.cambiar_estado(con, ids[:2], POR_ATENDER) == 2
    assert con.execute("SELECT COUNT(*) FROM bitacora WHERE accion = 'ESTADO_FALTANTE_MASIVO'").fetchone()[0] == 3


def test_cambio_masivo_si_una_falla_no_cambia_ninguna(con, b):
    ids = [f["id_faltante"] for f in faltantes.listar(con, Filtro(*DIC))]
    with pytest.raises(ValueError, match="No se pudo actualizar el estado de las incidencias seleccionadas."):
        faltantes.cambiar_estado(con, ids + [9999], ATENDIDO)
    assert len(faltantes.listar(con, Filtro(*DIC))) == 3
    with pytest.raises(ValueError, match="al menos una"):
        faltantes.cambiar_estado(con, [], ATENDIDO)
