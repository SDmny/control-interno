"""RF-35: parámetros del sistema que el contador ajusta en Configuración.

Cada parámetro vive en configuracion_sistema (clave, valor, descripcion, fecha_actualizacion).
guardar() valida todo, escribe en una transacción y deja en la bitácora qué cambió; los valores
se aplican de inmediato porque cada módulo los lee de la base al usarlos.
"""
import sqlite3
from pathlib import Path

from control_interno.repos import configuracion
from control_interno.servicios import respaldos

MSG_UMBRAL = "El valor ingresado para el umbral de tolerancia no es válido."
MSG_CONSERVAR = "Indique cuántos respaldos automáticos conservar (de 1 a 365)."
MSG_FRECUENCIA = "Elija cada cuánto se hace el respaldo automático."
MSG_DIAS_AVISO = "Indique después de cuántos días avisar (de 1 a 90)."
MSG_MINUTOS = "Indique los minutos sin uso antes de pedir la contraseña (de 1 a 240)."
MSG_PLANTILLA = "No se encontró la plantilla del informe. Elija un archivo .docx existente."
MSG_FALLO = "No se pudo guardar la configuración. Intente nuevamente."

# clave -> (nombre para el contador, valor por omisión)
PARAMETROS = {
    "umbral_faltante_centavos": ("Umbral de faltantes", "100"),
    "carpeta_respaldos": ("Carpeta de respaldos automáticos", ""),
    "frecuencia_respaldo": ("Frecuencia del respaldo automático", "DIARIO"),
    "respaldos_a_conservar": ("Respaldos automáticos a conservar", "30"),
    "dias_aviso_respaldo_externo": ("Aviso sin respaldo fuera del equipo (días)", "7"),
    "plantilla_informe": ("Plantilla del informe financiero", ""),
    "minutos_inactividad": ("Minutos sin uso antes de pedir la contraseña", "15"),
}


def leer_todos(con: sqlite3.Connection) -> dict[str, str]:
    return {clave: configuracion.leer(con, clave, defecto) or "" for clave, (_, defecto)
            in PARAMETROS.items()}


def _entero(valor: str, minimo: int, maximo: int, mensaje: str) -> str:
    try:
        numero = int(str(valor).strip())
    except ValueError as e:
        raise ValueError(mensaje) from e
    if not minimo <= numero <= maximo:
        raise ValueError(mensaje)
    return str(numero)


def validar(clave: str, valor: str) -> str:
    """Regresa el valor normalizado o lanza ValueError con el mensaje para el contador."""
    valor = "" if valor is None else str(valor).strip()
    if clave == "umbral_faltante_centavos":
        return _entero(valor, 0, 10_000_000_00, MSG_UMBRAL)
    if clave == "respaldos_a_conservar":
        return _entero(valor, 1, 365, MSG_CONSERVAR)
    if clave == "dias_aviso_respaldo_externo":
        return _entero(valor, 1, 90, MSG_DIAS_AVISO)
    if clave == "minutos_inactividad":
        return _entero(valor, 1, 240, MSG_MINUTOS)
    if clave == "frecuencia_respaldo":
        if valor not in respaldos.FRECUENCIAS:
            raise ValueError(MSG_FRECUENCIA)
        return valor
    if clave == "carpeta_respaldos":
        if valor:
            respaldos.validar_carpeta(valor)  # ErrorRespaldo es ValueError con MSG_CARPETA
        return valor
    if clave == "plantilla_informe":
        if valor and (Path(valor).suffix.lower() != ".docx" or not Path(valor).is_file()):
            raise ValueError(MSG_PLANTILLA)
        return valor
    raise KeyError(clave)


def guardar(con: sqlite3.Connection, valores: dict[str, str]) -> list[str]:
    """Valida y guarda los parámetros. Regresa los nombres de los que cambiaron."""
    normales = {clave: validar(clave, valor) for clave, valor in valores.items()}
    actuales = leer_todos(con)
    cambios = {k: v for k, v in normales.items() if actuales.get(k) != v}
    if not cambios:
        return []
    try:
        with con:
            for clave, valor in cambios.items():
                con.execute(
                    "INSERT INTO configuracion_sistema (clave, valor, descripcion) VALUES (?, ?, ?) "
                    "ON CONFLICT(clave) DO UPDATE SET valor = excluded.valor, "
                    "fecha_actualizacion = CURRENT_TIMESTAMP",
                    (clave, valor, PARAMETROS[clave][0]))
            con.execute(
                "INSERT INTO bitacora (accion, detalles) VALUES ('CONFIGURACION', ?)",
                ("; ".join(f"{PARAMETROS[k][0]}: «{actuales.get(k, '')}» -> «{v}»"
                           for k, v in cambios.items()),))
    except sqlite3.Error as e:
        raise ValueError(MSG_FALLO) from e
    return [PARAMETROS[k][0] for k in cambios]
