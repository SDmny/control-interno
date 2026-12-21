"""Bloque H sin pantallas: respaldos (RF-34), parámetros (RF-35) y cierre de ejercicio (RF-09)."""
import sqlite3
from datetime import date, datetime, timedelta

import pytest

from control_interno.db import abrir_bd, migrar
from control_interno.importacion import excel_concentrado, excel_cortes, proceso
from control_interno.repos import cierres, configuracion, cortes, parametros, resultados
from control_interno.servicios import contrasenas, respaldos

from .datos_bloque_d import cargar

DIC = date(2026, 12, 20)


@pytest.fixture
def datos(con):
    return cargar(con, 2026, 12)  # cortes el 30/11 y el 11 y 12 de diciembre


def _bitacora(con, accion):
    return con.execute("SELECT detalles FROM bitacora WHERE accion = ?", (accion,)).fetchall()


# --- RF-34: respaldos ----------------------------------------------------------------
def test_respaldo_manual_y_restaurar(con, datos, tmp_path):
    ruta = respaldos.crear(con, tmp_path / "usb", "MANUAL")
    assert ruta.suffix == ".ci-respaldo" and ruta.exists()
    info = respaldos.leer_info(ruta)
    assert info["empresa"] == "Farmacia" and info["cifrado"] is False
    assert respaldos.listar(con)[0]["tipo"] == "MANUAL"

    cortes.eliminar(con, datos["ids"]["d1"])
    assert cortes.obtener(con, datos["ids"]["d1"]) is None
    hecho = respaldos.restaurar(con, ruta, carpeta_previo=tmp_path / "previos")
    assert cortes.obtener(con, datos["ids"]["d1"]) is not None
    assert hecho.previo.exists() and hecho.previo.parent == tmp_path / "previos"
    tipos = [f["tipo"] for f in respaldos.listar(con)]
    assert "PREVIO" in tipos
    assert _bitacora(con, "RESTAURACION")


def test_respaldo_cifrado_pide_contrasena(con, datos, tmp_path):
    ruta = respaldos.crear(con, tmp_path, "MANUAL", contrasena="secreta")
    assert respaldos.leer_info(ruta)["cifrado"] is True
    with pytest.raises(respaldos.FaltaContrasena):
        respaldos.extraer(ruta)
    with pytest.raises(respaldos.ErrorRespaldo, match="contraseña del respaldo no es correcta"):
        respaldos.restaurar(con, ruta, "otra", carpeta_previo=tmp_path)
    assert respaldos.extraer(ruta, "secreta")
    respaldos.restaurar(con, ruta, "secreta", carpeta_previo=tmp_path)


@pytest.mark.parametrize("contenido", [b"no soy un respaldo", b"", None])
def test_archivo_invalido_no_modifica_nada(con, datos, tmp_path, contenido):
    ruta = tmp_path / "malo.ci-respaldo"
    if contenido is None:  # respaldo verdadero pero alterado
        bueno = respaldos.crear(con, tmp_path, "MANUAL")
        datos_ = bytearray(bueno.read_bytes())
        datos_[-20] ^= 0xFF
        ruta.write_bytes(bytes(datos_))
    else:
        ruta.write_bytes(contenido)
    antes = respaldos.listar(con)
    with pytest.raises(respaldos.ErrorRespaldo) as e:
        respaldos.restaurar(con, ruta, carpeta_previo=tmp_path)
    assert str(e.value) == respaldos.MSG_INVALIDO
    assert len(respaldos.listar(con)) == len(antes)  # ni siquiera se hizo el respaldo previo


def test_otra_base_sqlite_no_es_respaldo(con, tmp_path):
    otra = tmp_path / "otra.db"
    c = sqlite3.connect(otra)
    c.execute("CREATE TABLE x (a)")
    c.commit()
    c.close()
    with pytest.raises(respaldos.ErrorRespaldo, match="no es un respaldo válido"):
        respaldos.leer_info(otra)


def test_respaldo_de_version_mas_nueva(con, tmp_path, monkeypatch):
    ruta = respaldos.crear(con, tmp_path, "MANUAL")
    monkeypatch.setattr(respaldos, "version_disponible", lambda: 1)
    with pytest.raises(respaldos.ErrorRespaldo, match="versión más nueva"):
        respaldos.extraer(ruta)


def test_restaurar_respaldo_viejo_aplica_migraciones(tmp_path):
    vieja = abrir_bd(":memory:")
    migrar(vieja)
    # Simula una base de una versión anterior (sin la migración 006).
    for trigger in ("cierre_sin_insertar_corte", "cierre_sin_editar_corte", "cierre_sin_borrar_corte"):
        vieja.execute(f"DROP TRIGGER {trigger}")
    vieja.execute("DROP TABLE ejercicio_cierre")
    vieja.execute("DELETE FROM configuracion_sistema WHERE clave IN "
                  "('carpeta_respaldos', 'frecuencia_respaldo', 'dias_aviso_respaldo_externo')")
    vieja.execute("UPDATE configuracion_sistema SET valor = '5' WHERE clave = 'version_esquema'")
    vieja.commit()
    ruta = respaldos.crear(vieja, tmp_path, "MANUAL")
    actual = abrir_bd(":memory:")
    migrar(actual)
    respaldos.restaurar(actual, ruta, carpeta_previo=tmp_path)
    assert actual.execute("SELECT valor FROM configuracion_sistema WHERE clave='version_esquema'"
                          ).fetchone()[0] == "6"
    assert actual.execute("SELECT COUNT(*) FROM ejercicio_cierre").fetchone()[0] == 0


def test_carpeta_sin_permiso(con, tmp_path):
    archivo = tmp_path / "soy-un-archivo"
    archivo.write_text("x")
    with pytest.raises(respaldos.ErrorRespaldo, match="No se puede escribir en la carpeta"):
        respaldos.crear(con, archivo / "sub", "MANUAL")


def test_automatico_una_vez_al_dia_y_conserva_n(con, tmp_path):
    configuracion.escribir(con, "carpeta_respaldos", str(tmp_path))
    configuracion.escribir(con, "respaldos_a_conservar", "3")
    dia = datetime(2026, 12, 1, 18, 0)
    assert respaldos.automatico(con, dia) is not None
    assert respaldos.automatico(con, dia + timedelta(hours=2)) is None  # mismo día
    for i in range(1, 5):
        assert respaldos.automatico(con, dia + timedelta(days=i)) is not None
    automaticos = [f for f in respaldos.listar(con) if f["tipo"] == "AUTOMATICO"]
    assert len(automaticos) == 3
    assert len(list(tmp_path.glob("*.ci-respaldo"))) == 3
    assert automaticos[0]["fecha"].startswith("2026-12-05")


@pytest.mark.parametrize("frecuencia,horas,toca", [
    ("SIEMPRE", 1, True), ("NUNCA", 48, False), ("SEMANAL", 24 * 6, False), ("SEMANAL", 24 * 7, True)])
def test_frecuencia_del_automatico(con, tmp_path, frecuencia, horas, toca):
    configuracion.escribir(con, "carpeta_respaldos", str(tmp_path))
    configuracion.escribir(con, "frecuencia_respaldo", "SIEMPRE")
    dia = datetime(2026, 12, 1, 9, 0)
    respaldos.automatico(con, dia)
    configuracion.escribir(con, "frecuencia_respaldo", frecuencia)
    assert respaldos.toca_automatico(con, dia + timedelta(hours=horas)) is toca


def test_aviso_sin_respaldo_externo(con, tmp_path):
    assert "Aún no hay un respaldo fuera del equipo" in respaldos.aviso_externo(con)
    respaldos.crear(con, tmp_path, "MANUAL", ahora=datetime(2026, 12, 1, 10))
    assert respaldos.aviso_externo(con, date(2026, 12, 8)) == ""
    assert respaldos.aviso_externo(con, date(2026, 12, 9)) == "Hace 8 días que no respalda fuera del equipo."
    respaldos.crear(con, tmp_path, "AUTOMATICO", ahora=datetime(2026, 12, 9, 10))
    assert respaldos.aviso_externo(con, date(2026, 12, 9))  # un automático no cuenta como externo


# --- RF-35: parámetros ---------------------------------------------------------------------
def test_parametros_validan_y_quedan_en_bitacora(con, tmp_path):
    with pytest.raises(ValueError, match="umbral de tolerancia no es válido"):
        parametros.guardar(con, {"umbral_faltante_centavos": "-1"})
    with pytest.raises(ValueError, match="de 1 a 365"):
        parametros.guardar(con, {"respaldos_a_conservar": "0"})
    with pytest.raises(ValueError, match="plantilla"):
        parametros.guardar(con, {"plantilla_informe": str(tmp_path / "no-existe.docx")})
    archivo = tmp_path / "f"
    archivo.write_text("x")
    with pytest.raises(ValueError, match="No se puede escribir en la carpeta"):
        parametros.guardar(con, {"carpeta_respaldos": str(archivo / "sub")})

    cambios = parametros.guardar(con, {"umbral_faltante_centavos": "500", "frecuencia_respaldo": "SEMANAL",
                                       "carpeta_respaldos": str(tmp_path / "resp")})
    assert len(cambios) == 3
    assert cortes.umbral(con) == 500  # se aplica de inmediato
    assert respaldos.carpeta_automatica(con) == tmp_path / "resp"
    assert "Umbral de faltantes" in _bitacora(con, "CONFIGURACION")[0][0]
    assert parametros.guardar(con, {"umbral_faltante_centavos": "500"}) == []


def test_contrasenas_scrypt(con):
    guardado = contrasenas.generar_hash("clave")
    assert guardado.startswith("scrypt$")
    assert contrasenas.verificar_hash("clave", guardado)
    assert not contrasenas.verificar_hash("otra", guardado)
    assert not contrasenas.verificar_hash("clave", "basura")
    assert not contrasenas.hay_contrasena(con)
    con.execute("INSERT INTO usuario_local (id, nombre, hash_contrasena, hash_clave_recuperacion) "
                "VALUES (1, 'Contador', ?, ?)", (guardado, guardado))
    assert contrasenas.hay_contrasena(con) and contrasenas.verificar_contador(con, "clave")


# --- RF-09: cierre de ejercicio -----------------------------------------------------------------
def _cerrar(con, tmp_path, anio=2026, mes=11, hoy=DIC):
    return cierres.cerrar(con, anio, mes, lambda: respaldos.crear(con, tmp_path, "PREVIO"), hoy=hoy)


def test_sin_operaciones(con, tmp_path):
    with pytest.raises(ValueError) as e:
        _cerrar(con, tmp_path)
    assert str(e.value) == cierres.MSG_SIN_DATOS


def test_fecha_de_cierre_no_futura(con, datos, tmp_path):
    with pytest.raises(ValueError, match="posterior a hoy"):
        _cerrar(con, tmp_path, 2026, 12)  # el 31/12 todavía no llega
    assert cierres.validar(con, 2026, 12, hoy=date(2026, 12, 31))


def test_cierre_consolida_archiva_y_respalda(con, datos, tmp_path):
    r = cierres.resumen(con, 2026, 11)
    assert (r.desde, r.hasta) == (date(2026, 11, 30), date(2026, 11, 30))
    assert r.cortes == 2 and r.totales["ventas"] == 150000 and r.faltantes_por_atender == 1

    hecho = _cerrar(con, tmp_path)
    assert respaldos.leer_info(hecho.ruta_respaldo)["tipo"] == "PREVIO"
    assert cierres.ultimo_cierre(con) == date(2026, 11, 30)
    assert cierres.primera_fecha_abierta(con) == date(2026, 12, 1)
    assert con.execute("SELECT COUNT(*) FROM registro_diario WHERE archivado = 1").fetchone()[0] == 2
    assert con.execute("SELECT COUNT(*) FROM registro_diario WHERE archivado = 0").fetchone()[0] == 5
    guardado = cierres.listar(con)[0]
    assert guardado["totales"]["cortes"] == 2
    assert {s["nombre"] for s in guardado["sucursales"]} == {"Suc 1", "Suc 2"}
    assert guardado["sucursales"][0]["meses"]["2026-11"]["ventas"] in (100000, 50000)
    assert _bitacora(con, "CIERRE_EJERCICIO")

    with pytest.raises(ValueError, match="ya está cerrado"):
        _cerrar(con, tmp_path)
    # El siguiente cierre empieza el día siguiente al anterior.
    assert cierres.resumen(con, 2027, 1).desde == date(2026, 12, 1)


def test_si_falla_el_respaldo_no_se_cierra(con, datos):
    def falla():
        raise respaldos.ErrorRespaldo(respaldos.MSG_CARPETA)
    with pytest.raises(ValueError) as e:
        cierres.cerrar(con, 2026, 11, falla, hoy=DIC)
    assert str(e.value) == cierres.MSG_RESPALDO
    assert cierres.ultimo_cierre(con) is None
    assert con.execute("SELECT COUNT(*) FROM registro_diario WHERE archivado = 1").fetchone()[0] == 0


def test_rf10_no_se_captura_antes_del_ultimo_cierre(con, datos, tmp_path):
    _cerrar(con, tmp_path)
    d = cortes.DatosCorte(id_sucursal=datos["s1"], id_turno=datos["turnos"]["s1v"],
                          fecha=date(2026, 11, 29), id_cajero=datos["ana"], ventas=100, efectivo=100)
    with pytest.raises(ValueError, match="ejercicio cerrado \\(cerrado hasta el 30/11/2026\\)"):
        cortes.guardar(con, d, hoy=DIC)
    # Un corte cerrado no se edita, no se mueve ni se borra.
    n1 = datos["ids"]["n1"]
    with pytest.raises(ValueError, match="ejercicio cerrado"):
        cortes.eliminar(con, n1)
    abierto = datos["ids"]["d1"]
    movido = cortes.DatosCorte(id_sucursal=datos["s1"], id_turno=datos["turnos"]["s1m"],
                               fecha=date(2026, 11, 15), id_cajero=datos["ana"], ventas=1, efectivo=1)
    with pytest.raises(ValueError, match="ejercicio cerrado"):
        cortes.guardar(con, movido, abierto, hoy=DIC)
    # Diciembre sigue abierto.
    d.fecha = date(2026, 12, 1)
    assert cortes.guardar(con, d, hoy=DIC).id_registro


def test_la_base_tambien_lo_impide(con, datos, tmp_path):
    _cerrar(con, tmp_path)
    n1 = datos["ids"]["n1"]
    for sql in (f"UPDATE registro_diario SET total_ventas = 1 WHERE id_registro = {n1}",
                f"DELETE FROM registro_diario WHERE id_registro = {n1}",
                f"UPDATE registro_diario SET fecha = '2026-11-01' WHERE id_registro = {datos['ids']['d1']}"):
        with pytest.raises(sqlite3.IntegrityError, match="ejercicio cerrado"):
            con.execute(sql)


def test_meses_cerrados_bloquean_gastos(con, datos, tmp_path):
    _cerrar(con, tmp_path)
    assert resultados.mes_cerrado(con, 2026, 11)
    assert not resultados.mes_cerrado(con, 2026, 12)
    with pytest.raises(ValueError, match="ejercicio cerrado"):
        resultados.guardar_gasto(con, 2026, 11, datos["s1"], 1000)


def test_importacion_aparta_fechas_cerradas(con, datos, tmp_path, monkeypatch):
    _cerrar(con, tmp_path)
    leidos = excel_cortes.Resultado(cortes=[
        excel_cortes.CorteLeido("Nov", 5, date(2026, 11, 20), "Suc 1", None, "Matutino", ventas=100, efectivo=100),
        excel_cortes.CorteLeido("Dic", 6, date(2026, 12, 2), "Suc 1", None, "Matutino", ventas=100, efectivo=100),
    ], hojas=1)
    monkeypatch.setattr(excel_cortes, "leer", lambda *a, **k: leidos)
    archivo = proceso.analizar(con, tmp_path / "libro.xlsx")
    assert archivo.validos == 1
    assert "ejercicio cerrado" in archivo.errores[0].mensaje

    conc = excel_concentrado.Resultado(ventas=[
        excel_concentrado.VentaMensual(2026, 11, "Suc 1", None, 5000),
        excel_concentrado.VentaMensual(2026, 12, "Suc 1", None, 6000)])
    monkeypatch.setattr(excel_cortes, "leer", lambda *a, **k: excel_cortes.Resultado())
    monkeypatch.setattr(excel_concentrado, "leer", lambda *a, **k: conc)
    archivo = proceso.analizar(con, tmp_path / "concentrado.xlsx")
    assert [v.mes for v in archivo.concentrado.ventas] == [12]
    assert "ejercicio cerrado" in archivo.concentrado.avisos[-1]


def test_respaldo_con_transaccion_abierta_no_se_queda_esperando(con, tmp_path):
    con.execute("UPDATE configuracion_sistema SET valor = '1' WHERE clave = 'umbral_faltante_centavos'")
    with pytest.raises(respaldos.ErrorRespaldo):
        respaldos.crear(con, tmp_path, "MANUAL")
    con.rollback()
    assert respaldos.crear(con, tmp_path, "MANUAL").exists()
