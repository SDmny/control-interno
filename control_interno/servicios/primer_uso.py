"""RF-03: asistente de configuración inicial (sin Qt).

Pasos: 1 contraseña y clave de recuperación, 2 datos de la empresa, 3 sucursales y turnos,
4 carpeta de respaldos automáticos, 5 (opcional) migrar los Excel actuales.
El último paso terminado se guarda en configuracion_sistema: si el asistente se cierra antes de
terminar, al reabrir continúa desde ahí.
Con config.PEDIR_CONTRASENA apagado se salta el paso 1; los demás conservan su número interno.
"""
import sqlite3

from control_interno import config
from control_interno.repos import configuracion, empresa, parametros, sucursales, turnos
from control_interno.servicios import contrasenas, respaldos

PASOS = ["Contraseña", "Empresa", "Sucursales y turnos", "Respaldos", "Migración"]
TURNOS_INICIALES = ["Matutino", "Vespertino"]
MSG_SIN_SUCURSAL = "Agregue al menos una sucursal."
MSG_SIN_TURNO = "Escriba al menos un turno para las sucursales nuevas."
_CLAVE_PASO = "asistente_paso"
_CLAVE_COMPLETO = "asistente_completo"


def primer_paso() -> int:
    return 1 if config.PEDIR_CONTRASENA else 2


def completo(con: sqlite3.Connection) -> bool:
    return configuracion.leer(con, _CLAVE_COMPLETO, "0") == "1"


def requiere_asistente(con: sqlite3.Connection) -> bool:
    """Sin contraseña o sin terminar el asistente, el programa no abre la ventana principal."""
    return not completo(con) or (config.PEDIR_CONTRASENA and not contrasenas.hay_contrasena(con))


def paso_guardado(con: sqlite3.Connection) -> int:
    """Último paso terminado (0 = ninguno)."""
    try:
        return int(configuracion.leer(con, _CLAVE_PASO, "0") or 0)
    except ValueError:
        return 0


def paso_inicial(con: sqlite3.Connection) -> int:
    """Paso (1..5) donde se reabre el asistente: el primero que falte, o el siguiente al guardado."""
    if config.PEDIR_CONTRASENA and not contrasenas.hay_contrasena(con):
        return 1
    if empresa.obtener(con) is None:
        return 2
    if not sucursales.listar(con):
        return 3
    return min(max(paso_guardado(con) + 1, 4), len(PASOS))


def marcar_paso(con: sqlite3.Connection, paso: int) -> None:
    if paso > paso_guardado(con):
        configuracion.escribir(con, _CLAVE_PASO, str(paso))


def terminar(con: sqlite3.Connection) -> None:
    marcar_paso(con, len(PASOS))
    configuracion.escribir(con, _CLAVE_COMPLETO, "1")
    with con:
        con.execute("INSERT INTO bitacora (accion, detalles) VALUES ('CONFIGURACION', ?)",
                    ("Se terminó el asistente de configuración inicial.",))


def guardar_sucursales(con: sqlite3.Connection, nuevas: list[tuple[str, str | None]],
                       nombres_turnos: list[str]) -> list[int]:
    """Paso 3: da de alta las sucursales nuevas con sus turnos iniciales. Todo o nada."""
    nuevas = [(n.strip(), (c or "").strip() or None) for n, c in nuevas if (n or "").strip()]
    nombres_turnos = [t.strip() for t in nombres_turnos if t.strip()]
    if not nuevas and not sucursales.listar(con):
        raise ValueError(MSG_SIN_SUCURSAL)
    if nuevas and not nombres_turnos:
        raise ValueError(MSG_SIN_TURNO)
    vistos = set()
    for nombre, _ in nuevas:
        if nombre.casefold() in vistos:
            raise ValueError(sucursales.MSG_DUPLICADA)
        vistos.add(nombre.casefold())
    ids: list[int] = []
    try:
        for nombre, clave in nuevas:
            ids.append(sucursales.crear(con, nombre, clave=clave))
        for turno in dict.fromkeys(nombres_turnos):
            turnos.crear_en_varias(con, ids, turno)
    except Exception:
        # Los repos confirman cada alta; si una falla se quitan las recién creadas (no tienen
        # operaciones), para que el paso quede todo o nada.
        with con:
            for id_sucursal in ids:
                con.execute("DELETE FROM turno WHERE id_sucursal = ?", (id_sucursal,))
                con.execute("DELETE FROM sucursal WHERE id_sucursal = ?", (id_sucursal,))
        raise
    return ids


def guardar_carpeta(con: sqlite3.Connection, carpeta: str) -> None:
    """Paso 4: la carpeta debe poder escribirse (mensaje de la ERS si no)."""
    carpeta = (carpeta or "").strip() or str(respaldos.carpeta_automatica(con))
    respaldos.validar_carpeta(carpeta)
    parametros.guardar(con, {"carpeta_respaldos": carpeta})
