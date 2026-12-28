"""Bloque G sin pantallas: acceso (RF-01), perfil (RF-02) y asistente de primer uso (RF-03)."""
from datetime import datetime, timedelta

import pytest

from control_interno.repos import configuracion, empresa, sucursales, turnos
from control_interno.servicios import acceso, contrasenas, primer_uso, respaldos

AHORA = datetime(2026, 12, 21, 10, 0, 0)

pytestmark = pytest.mark.usefixtures("con_contrasena")


CLAVE = {}


@pytest.fixture
def contador(con):
    CLAVE["actual"] = acceso.crear_contador(con, "Ana Contadora", "secreta123", "secreta123",
                                            "ana@ejemplo.mx")
    return con


# --- RF-01 ---------------------------------------------------------------------------------
@pytest.mark.parametrize("mala", ["", "corta1", "sinnumeros", "12345678"])
def test_contrasena_nueva_minimo_8_con_letras_y_numeros(mala):
    with pytest.raises(ValueError, match="al menos 8 caracteres"):
        acceso.validar_nueva(mala)


def test_confirmacion_distinta(con):
    with pytest.raises(ValueError, match=acceso.MSG_NO_COINCIDEN):
        acceso.crear_contador(con, "Ana", "secreta123", "secreta124")
    assert not contrasenas.hay_contrasena(con)


def test_nunca_texto_plano(contador):
    fila = contador.execute("SELECT * FROM usuario_local").fetchone()
    assert "secreta123" not in fila["hash_contrasena"]
    assert fila["hash_contrasena"].startswith("scrypt$")
    assert CLAVE['actual'] not in fila["hash_clave_recuperacion"]


def test_clave_de_recuperacion_formato(contador):
    partes = CLAVE['actual'].split("-")
    assert len(partes) == 4 and all(len(p) == 5 for p in partes)
    assert acceso.normalizar_clave(CLAVE['actual'].lower().replace("-", " ")) == CLAVE['actual']


def test_acceso_correcto_guarda_ultimo_acceso(contador):
    assert acceso.iniciar_sesion(contador, "secreta123", AHORA).correcto
    assert acceso.contador(contador)["ultimo_acceso"] == "2026-12-21T10:00:00"


def test_contrasena_incorrecta_y_bloqueo_de_un_minuto(contador):
    for _ in range(4):
        r = acceso.iniciar_sesion(contador, "mala", AHORA)
        assert not r.correcto and r.mensaje == acceso.MSG_INCORRECTA
    r = acceso.iniciar_sesion(contador, "mala", AHORA)
    assert r.segundos_bloqueo == 60 and "Espere 60 segundos" in r.mensaje
    # Bloqueado: ni la correcta entra.
    r = acceso.iniciar_sesion(contador, "secreta123", AHORA + timedelta(seconds=30))
    assert not r.correcto and r.segundos_bloqueo == 30
    assert acceso.iniciar_sesion(contador, "secreta123", AHORA + timedelta(seconds=61)).correcto
    detalles = [f[0] for f in contador.execute("SELECT detalles FROM bitacora WHERE accion = 'ACCESO'")]
    assert any("bloqueado 1 minuto" in d for d in detalles)


def test_bloqueo_sobrevive_a_reabrir(contador):
    for _ in range(5):
        acceso.iniciar_sesion(contador, "mala", AHORA)
    # Se guarda en la base, no en memoria.
    assert configuracion.leer(contador, "acceso_bloqueado_hasta")
    assert acceso.segundos_bloqueo(contador, AHORA + timedelta(seconds=10)) == 50


def test_acierto_reinicia_los_intentos(contador):
    for _ in range(4):
        acceso.iniciar_sesion(contador, "mala", AHORA)
    assert acceso.iniciar_sesion(contador, "secreta123", AHORA).correcto
    assert acceso.iniciar_sesion(contador, "mala", AHORA).segundos_bloqueo == 0


def test_restablecer_con_clave_de_recuperacion(contador):
    with pytest.raises(ValueError, match=acceso.MSG_CLAVE):
        acceso.restablecer(contador, "AAAAA-BBBBB-CCCCC-DDDDD", "nueva1234", "nueva1234", AHORA)
    otra = acceso.restablecer(contador, CLAVE['actual'].lower(), "nueva1234", "nueva1234", AHORA)
    assert otra != CLAVE['actual']
    assert acceso.iniciar_sesion(contador, "nueva1234", AHORA).correcto
    assert not acceso.iniciar_sesion(contador, "secreta123", AHORA).correcto
    with pytest.raises(ValueError, match=acceso.MSG_CLAVE):  # la clave usada ya no sirve
        acceso.restablecer(contador, CLAVE['actual'], "otra12345", "otra12345", AHORA)
    acceso.restablecer(contador, otra, "otra12345", "otra12345", AHORA)


def test_restablecer_cuenta_para_el_bloqueo(contador):
    for _ in range(5):
        with pytest.raises(ValueError):
            acceso.restablecer(contador, "mala", "nueva1234", "nueva1234", AHORA)
    with pytest.raises(ValueError, match="Espere"):
        acceso.restablecer(contador, CLAVE['actual'], "nueva1234", "nueva1234", AHORA)


# --- RF-02 ------------------------------------------------------------------------------------
def test_perfil_nombre_obligatorio_y_actualiza(contador):
    with pytest.raises(ValueError, match=acceso.MSG_NOMBRE):
        acceso.actualizar_perfil(contador, "  ")
    acceso.actualizar_perfil(contador, "Ana María", "", "443 000 0000")
    fila = acceso.contador(contador)
    assert (fila["nombre"], fila["correo"], fila["telefono"]) == ("Ana María", None, "443 000 0000")


def test_cambiar_contrasena(contador):
    with pytest.raises(ValueError, match=acceso.MSG_ACTUAL):
        acceso.cambiar_contrasena(contador, "mala", "nueva1234", "nueva1234")
    with pytest.raises(ValueError, match=acceso.MSG_NO_COINCIDEN):
        acceso.cambiar_contrasena(contador, "secreta123", "nueva1234", "nueva12345")
    acceso.cambiar_contrasena(contador, "secreta123", "nueva1234", "nueva1234")
    assert contrasenas.verificar_contador(contador, "nueva1234")


def test_nueva_clave_de_recuperacion(contador):
    with pytest.raises(ValueError, match=acceso.MSG_ACTUAL):
        acceso.nueva_clave_recuperacion(contador, "mala")
    otra = acceso.nueva_clave_recuperacion(contador, "secreta123")
    with pytest.raises(ValueError, match=acceso.MSG_CLAVE):
        acceso.restablecer(contador, CLAVE['actual'], "nueva1234", "nueva1234", AHORA)
    acceso.restablecer(contador, otra, "nueva1234", "nueva1234", AHORA)


def test_nombre_del_contador_en_el_informe(contador, tmp_path):
    from docx import Document

    from control_interno.informes import informe_financiero
    empresa.guardar(contador, "Farmacia")
    ruta = informe_financiero.generar_estado_resultados(contador, 2026, 11, tmp_path / "er.docx")
    textos = [p.text for p in Document(str(ruta)).paragraphs]
    assert "Elaboró: Ana Contadora" in textos


# --- RF-03 -------------------------------------------------------------------------------------
def test_asistente_pasos_y_continuar(con, tmp_path):
    assert primer_uso.requiere_asistente(con) and primer_uso.paso_inicial(con) == 1
    acceso.crear_contador(con, "Ana", "secreta123")
    primer_uso.marcar_paso(con, 1)
    assert primer_uso.paso_inicial(con) == 2
    empresa.guardar(con, "Farmacia")
    primer_uso.marcar_paso(con, 2)
    assert primer_uso.paso_inicial(con) == 3
    with pytest.raises(ValueError, match=primer_uso.MSG_SIN_SUCURSAL):
        primer_uso.guardar_sucursales(con, [], ["Matutino"])
    ids = primer_uso.guardar_sucursales(con, [("CD", "100"), ("Suc 1", None)], ["Matutino", " Vespertino"])
    assert [t["nombre_turno"] for t in turnos.listar(con, ids[0])] == ["Matutino", "Vespertino"]
    primer_uso.marcar_paso(con, 3)
    assert primer_uso.paso_inicial(con) == 4  # se cerró aquí: al reabrir continúa en el 4
    primer_uso.guardar_carpeta(con, str(tmp_path / "resp"))
    assert configuracion.leer(con, "carpeta_respaldos") == str(tmp_path / "resp")
    primer_uso.marcar_paso(con, 4)
    assert primer_uso.paso_inicial(con) == 5
    assert primer_uso.requiere_asistente(con)
    primer_uso.terminar(con)
    assert not primer_uso.requiere_asistente(con)


def test_sucursales_del_asistente_todo_o_nada(con):
    empresa.guardar(con, "Farmacia")
    sucursales.crear(con, "Suc 2")
    with pytest.raises(ValueError, match=sucursales.MSG_DUPLICADA):
        primer_uso.guardar_sucursales(con, [("CD", None), ("Suc 2", None)], ["Matutino"])
    assert [s["nombre"] for s in sucursales.listar(con)] == ["Suc 2"]
    with pytest.raises(ValueError, match=sucursales.MSG_DUPLICADA):
        primer_uso.guardar_sucursales(con, [("CD", None), ("cd", None)], ["Matutino"])
    with pytest.raises(ValueError, match=primer_uso.MSG_SIN_TURNO):
        primer_uso.guardar_sucursales(con, [("CD", None)], [" "])
    assert primer_uso.guardar_sucursales(con, [], []) == []  # ya hay una: puede seguir


def test_carpeta_sin_permisos(con, tmp_path):
    archivo = tmp_path / "no-es-carpeta"
    archivo.write_text("x")
    with pytest.raises(ValueError, match="No se puede escribir en la carpeta seleccionada"):
        primer_uso.guardar_carpeta(con, str(archivo / "sub"))


def test_restaurar_respaldo_viejo_conserva_contrasena(con, tmp_path):
    empresa.guardar(con, "Farmacia")
    viejo = respaldos.crear(con, tmp_path, "MANUAL")  # antes de la contraseña
    acceso.crear_contador(con, "Ana", "secreta123")
    primer_uso.terminar(con)
    respaldos.restaurar(con, viejo, carpeta_previo=tmp_path / "previo")
    assert contrasenas.verificar_contador(con, "secreta123")
    assert not primer_uso.requiere_asistente(con)
