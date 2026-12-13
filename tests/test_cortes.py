"""Bloque C: captura del corte diario (RF-10 a RF-14, RF-19) sin pantalla."""
import sqlite3
from datetime import date

import pytest

from control_interno.repos import cajeros, configuracion, cortes, empresa, sucursales, turnos

HOY = date(2026, 12, 13)


@pytest.fixture
def base(con):
    empresa.guardar(con, "Farmacia")
    s = sucursales.crear(con, "Suc 1")
    mat = turnos.crear(con, s, "Matutino")
    ves = turnos.crear(con, s, "Vespertino")
    caj = cajeros.crear(con, "Ana López", s)
    return {"suc": s, "mat": mat, "ves": ves, "caj": caj}


def _datos(b, **cambios):
    d = dict(id_sucursal=b["suc"], id_turno=b["mat"], fecha=date(2026, 12, 12), id_cajero=b["caj"],
             ventas=867850, efectivo=827400, salidas=42000, concepto="Compra de garrafones")
    d.update(cambios)
    return cortes.DatosCorte(**d)


def _faltante(con, id_registro):
    return con.execute("SELECT * FROM faltantes_caja WHERE id_registro = ?", (id_registro,)).fetchone()


# --- RF-10 ---------------------------------------------------------------
def test_alta_guarda_cabecera_y_montos(con, base):
    g = cortes.guardar(con, _datos(base), hoy=HOY)
    r = cortes.obtener(con, g.id_registro)
    assert (r["id_sucursal"], r["id_turno"], r["fecha"]) == (base["suc"], base["mat"], "2026-12-12")
    assert r["origen"] == "CAPTURA"
    assert r["cajero"] == "Ana López"
    assert r["diferencia_corte"] == g.diferencia == 1550


def test_corte_duplicado_avisa_con_el_id_existente(con, base):
    g = cortes.guardar(con, _datos(base), hoy=HOY)
    with pytest.raises(cortes.CorteDuplicado) as e:
        cortes.guardar(con, _datos(base, ventas=1), hoy=HOY)
    assert e.value.id_registro == g.id_registro
    assert str(e.value) == ("El corte para este turno y fecha ya ha sido registrado. "
                            "¿Desea abrirlo para editarlo?")
    # otro turno el mismo día sí se puede
    cortes.guardar(con, _datos(base, id_turno=base["ves"]), hoy=HOY)


def test_fecha_futura_no_se_acepta(con, base):
    with pytest.raises(ValueError, match="posterior a hoy"):
        cortes.guardar(con, _datos(base, fecha=date(2026, 12, 14)), hoy=HOY)
    cortes.guardar(con, _datos(base, fecha=HOY), hoy=HOY)  # hoy sí


def test_turno_inactivo_o_de_otra_sucursal(con, base):
    turnos.cambiar_estado(con, base["ves"], False)
    with pytest.raises(ValueError, match="turno activo"):
        cortes.guardar(con, _datos(base, id_turno=base["ves"]), hoy=HOY)
    otra = sucursales.crear(con, "Suc 2")
    t_otra = turnos.crear(con, otra, "Matutino")
    with pytest.raises(ValueError, match="turno activo"):
        cortes.guardar(con, _datos(base, id_turno=t_otra), hoy=HOY)


def test_sucursal_inactiva(con, base):
    sucursales.cambiar_estado(con, base["suc"], False)
    with pytest.raises(ValueError, match="sucursal activa"):
        cortes.guardar(con, _datos(base), hoy=HOY)


# --- RF-11 / RF-12 --------------------------------------------------------
@pytest.mark.parametrize("campo", ["ventas", "efectivo", "tarjeta", "transferencia"])
def test_montos_negativos(con, base, campo):
    with pytest.raises(ValueError, match="igual o mayor a cero"):
        cortes.guardar(con, _datos(base, **{campo: -1}), hoy=HOY)


def test_salida_sin_concepto(con, base):
    with pytest.raises(ValueError, match="motivo de la salida"):
        cortes.guardar(con, _datos(base, concepto="  "), hoy=HOY)
    # sin salida no se pide concepto; salida negativa (ajuste del Excel) tampoco
    cortes.guardar(con, _datos(base, salidas=0, concepto=""), hoy=HOY)
    cortes.guardar(con, _datos(base, id_turno=base["ves"], salidas=-500, concepto=""), hoy=HOY)


def test_vale_puede_ser_negativo(con, base):
    g = cortes.guardar(con, _datos(base, ventas=1000, efectivo=1100, salidas=0, vale=-100), hoy=HOY)
    assert g.diferencia == 0


# --- RF-13 ---------------------------------------------------------------
def test_diferencia_en_base_igual_a_la_de_pantalla(con, base):
    d = _datos(base, ventas=100000, efectivo=50000, tarjeta=30000, transferencia=10000,
               vale=500, salidas=4000)
    g = cortes.guardar(con, d, hoy=HOY)
    assert cortes.obtener(con, g.id_registro)["diferencia_corte"] == d.diferencia == -5500


# --- RF-14 ---------------------------------------------------------------
def test_sin_cajero(con, base):
    with pytest.raises(ValueError, match="cajero responsable"):
        cortes.guardar(con, _datos(base, id_cajero=None), hoy=HOY)


def test_cajero_inactivo(con, base):
    g = cortes.guardar(con, _datos(base), hoy=HOY)
    cajeros.cambiar_estado(con, base["caj"], False)
    with pytest.raises(ValueError, match="inactivo"):
        cortes.guardar(con, _datos(base, id_turno=base["ves"]), hoy=HOY)
    # al editar un corte que ya lo tenía, se puede conservar
    cortes.guardar(con, _datos(base, ventas=1), g.id_registro, hoy=HOY)


# --- RF-19 ---------------------------------------------------------------
def test_faltante_se_crea_al_llegar_al_umbral(con, base):
    g = cortes.guardar(con, _datos(base, ventas=1100, efectivo=1000, salidas=0), hoy=HOY)  # -1.00
    assert g.faltante == "creado"
    f = _faltante(con, g.id_registro)
    assert (f["importe"], f["estado"]) == (-100, "POR_ATENDER")


def test_abajo_del_umbral_no_crea_faltante(con, base):
    g = cortes.guardar(con, _datos(base, ventas=1099, efectivo=1000, salidas=0), hoy=HOY)  # -0.99
    assert g.faltante == ""
    assert _faltante(con, g.id_registro) is None


def test_sobrante_tambien_crea_incidencia(con, base):
    g = cortes.guardar(con, _datos(base), hoy=HOY)  # +15.50
    assert _faltante(con, g.id_registro)["importe"] == 1550


def test_umbral_configurable(con, base):
    configuracion.escribir(con, "umbral_faltante_centavos", "5000")
    g = cortes.guardar(con, _datos(base), hoy=HOY)  # 15.50 < 50.00
    assert _faltante(con, g.id_registro) is None


def test_editar_ajusta_o_quita_el_faltante(con, base):
    g = cortes.guardar(con, _datos(base), hoy=HOY)
    g2 = cortes.guardar(con, _datos(base, efectivo=827000), g.id_registro, hoy=HOY)
    assert g2.faltante == "actualizado"
    assert _faltante(con, g.id_registro)["importe"] == 1150
    g3 = cortes.guardar(con, _datos(base, efectivo=825850), g.id_registro, hoy=HOY)  # cuadra
    assert g3.faltante == "quitado"
    assert _faltante(con, g.id_registro) is None


def test_faltante_atendido_se_conserva(con, base):
    g = cortes.guardar(con, _datos(base), hoy=HOY)
    con.execute("UPDATE faltantes_caja SET estado = 'ATENDIDO' WHERE id_registro = ?", (g.id_registro,))
    cortes.guardar(con, _datos(base, efectivo=825850), g.id_registro, hoy=HOY)
    assert _faltante(con, g.id_registro)["estado"] == "ATENDIDO"


def test_si_falla_el_faltante_no_se_guarda_el_corte(con, base):
    con.execute("""CREATE TRIGGER falla BEFORE INSERT ON faltantes_caja
                   BEGIN SELECT RAISE(ABORT, 'disco lleno'); END""")
    with pytest.raises(ValueError, match="No se pudo guardar el corte"):
        cortes.guardar(con, _datos(base), hoy=HOY)
    assert con.execute("SELECT COUNT(*) FROM registro_diario").fetchone()[0] == 0


# --- edición y meses anteriores --------------------------------------------
def test_editar_mes_anterior_deja_bitacora(con, base):
    g = cortes.guardar(con, _datos(base, fecha=date(2026, 11, 30)), hoy=HOY)
    assert con.execute("SELECT COUNT(*) FROM bitacora").fetchone()[0] == 0  # alta no
    cortes.guardar(con, _datos(base, fecha=date(2026, 11, 30), ventas=1), g.id_registro, hoy=HOY)
    fila = con.execute("SELECT accion, detalles FROM bitacora").fetchone()
    assert fila["accion"] == "EDITAR_CORTE_MES_ANTERIOR"
    assert "2026-11-30" in fila["detalles"]


def test_corte_archivado_no_se_edita(con, base):
    g = cortes.guardar(con, _datos(base), hoy=HOY)
    con.execute("UPDATE registro_diario SET archivado = 1 WHERE id_registro = ?", (g.id_registro,))
    with pytest.raises(ValueError, match="ejercicio cerrado"):
        cortes.guardar(con, _datos(base, ventas=1), g.id_registro, hoy=HOY)


def test_listar_mes(con, base):
    cortes.guardar(con, _datos(base, fecha=date(2026, 12, 1)), hoy=HOY)
    cortes.guardar(con, _datos(base, fecha=date(2026, 12, 2)), hoy=HOY)
    cortes.guardar(con, _datos(base, fecha=date(2026, 11, 2)), hoy=HOY)
    filas = cortes.listar_mes(con, base["suc"], 2026, 12)
    assert [f["fecha"] for f in filas] == ["2026-12-02", "2026-12-01"]
    assert filas[0]["estado_faltante"] == "POR_ATENDER"


def test_restriccion_unique_sigue_en_la_base(con, base):
    cortes.guardar(con, _datos(base), hoy=HOY)
    with pytest.raises(sqlite3.IntegrityError):
        con.execute("INSERT INTO registro_diario (id_sucursal, id_turno, fecha) VALUES (?, ?, ?)",
                    (base["suc"], base["mat"], "2026-12-12"))


# --- cambiar fecha o turno de un corte guardado -----------------------------
def test_cambiar_fecha_y_turno_conserva_el_corte_y_su_faltante(con, base):
    g = cortes.guardar(con, _datos(base), hoy=HOY)
    nuevo = _datos(base, id_turno=base["ves"], fecha=date(2026, 12, 11))
    assert cortes.cambia_origen(cortes.obtener(con, g.id_registro), nuevo)
    cortes.guardar(con, nuevo, g.id_registro, hoy=HOY)
    r = cortes.obtener(con, g.id_registro)
    assert (r["fecha"], r["id_turno"]) == ("2026-12-11", base["ves"])
    assert _faltante(con, g.id_registro) is not None
    assert con.execute("SELECT COUNT(*) FROM registro_diario").fetchone()[0] == 1
    fila = con.execute("SELECT accion, detalles FROM bitacora").fetchone()
    assert fila["accion"] == "CAMBIO_FECHA_TURNO_CORTE"
    assert "2026-12-12 Matutino -> 2026-12-11 Vespertino" in fila["detalles"]


def test_no_se_puede_mover_a_un_turno_y_fecha_ocupados(con, base):
    g = cortes.guardar(con, _datos(base), hoy=HOY)
    otro = cortes.guardar(con, _datos(base, id_turno=base["ves"]), hoy=HOY)
    with pytest.raises(cortes.CorteDuplicado) as e:
        cortes.guardar(con, _datos(base, id_turno=base["ves"]), g.id_registro, hoy=HOY)
    assert e.value.id_registro == otro.id_registro


def test_no_se_puede_mover_a_fecha_futura(con, base):
    g = cortes.guardar(con, _datos(base), hoy=HOY)
    with pytest.raises(ValueError, match="posterior a hoy"):
        cortes.guardar(con, _datos(base, fecha=date(2026, 12, 20)), g.id_registro, hoy=HOY)


def test_turno_inactivo_se_conserva_al_editar(con, base):
    g = cortes.guardar(con, _datos(base), hoy=HOY)
    turnos.cambiar_estado(con, base["mat"], False)
    cortes.guardar(con, _datos(base, ventas=1), g.id_registro, hoy=HOY)
    # pero no se puede mover otro corte a ese turno inactivo
    g2 = cortes.guardar(con, _datos(base, id_turno=base["ves"]), hoy=HOY)
    with pytest.raises(ValueError, match="turno activo"):
        cortes.guardar(con, _datos(base, fecha=date(2026, 12, 1)), g2.id_registro, hoy=HOY)
