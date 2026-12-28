"""RF-01 y RF-02: contraseña del contador, bloqueo por intentos, clave de recuperación y perfil.

Sin Qt. Las contraseñas se guardan con scrypt (servicios/contrasenas.py), nunca en texto plano.
Los intentos fallidos y el fin del bloqueo se guardan en configuracion_sistema para que cerrar y
volver a abrir el programa no los reinicie.
"""
import secrets
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta

from control_interno import config
from control_interno.repos import configuracion
from control_interno.servicios import contrasenas

MSG_INCORRECTA = "Contraseña incorrecta. Intente nuevamente."
MSG_BLOQUEO = "Demasiados intentos fallidos. Espere {segundos} segundos para intentar de nuevo."
MSG_VACIA = "Escriba su contraseña."
MSG_REGLAS = "La contraseña debe tener al menos 8 caracteres, con letras y números."
MSG_NO_COINCIDEN = "Las contraseñas no coinciden."
MSG_ACTUAL = "La contraseña actual no es correcta."
MSG_CLAVE = "La clave de recuperación no es correcta."
MSG_NOMBRE = "Debe escribir el nombre del contador."
MSG_FALLO_PERFIL = "No se pudo actualizar el perfil. Intente nuevamente."
MSG_SIN_CONTADOR = "Todavía no se ha creado la contraseña del contador."

INTENTOS_MAXIMOS = 5
DURACION_BLOQUEO = timedelta(minutes=1)
_CLAVE_INTENTOS = "acceso_intentos_fallidos"
_CLAVE_BLOQUEO = "acceso_bloqueado_hasta"
# Sin 0/O ni 1/I/L para que se pueda copiar a mano sin dudas.
_ALFABETO = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
_GRUPOS, _POR_GRUPO = 4, 5


@dataclass
class Intento:
    correcto: bool
    mensaje: str = ""
    segundos_bloqueo: int = 0  # > 0: no se puede intentar hasta que pase


# --- reglas -----------------------------------------------------------------------
def validar_nueva(contrasena: str, confirmacion: str | None = None) -> str:
    """Mínimo 8 caracteres con letras y números (RF-01). Regresa la contraseña o ValueError."""
    contrasena = contrasena or ""
    if (len(contrasena) < 8 or not any(c.isalpha() for c in contrasena)
            or not any(c.isdigit() for c in contrasena)):
        raise ValueError(MSG_REGLAS)
    if confirmacion is not None and confirmacion != contrasena:
        raise ValueError(MSG_NO_COINCIDEN)
    return contrasena


def generar_clave_recuperacion() -> str:
    """Cuatro grupos de cinco letras y números, p. ej. K7QPM-2XW4N-…"""
    letras = "".join(secrets.choice(_ALFABETO) for _ in range(_GRUPOS * _POR_GRUPO))
    return "-".join(letras[i:i + _POR_GRUPO] for i in range(0, len(letras), _POR_GRUPO))


def normalizar_clave(clave: str) -> str:
    """Acepta minúsculas, espacios y sin guiones; regresa el formato con guiones."""
    limpia = "".join(c for c in (clave or "").upper() if c.isalnum())
    return "-".join(limpia[i:i + _POR_GRUPO] for i in range(0, len(limpia), _POR_GRUPO))


# --- contador -----------------------------------------------------------------------
def contador(con: sqlite3.Connection) -> sqlite3.Row | None:
    return con.execute("SELECT id, nombre, correo, telefono, ultimo_acceso FROM usuario_local "
                       "WHERE id = 1").fetchone()


def nombre_contador(con: sqlite3.Connection) -> str:
    fila = contador(con)
    return fila["nombre"] if fila else ""


def _texto(valor: str | None) -> str | None:
    valor = (valor or "").strip()
    return valor or None


def crear_contador(con: sqlite3.Connection, nombre: str, contrasena: str,
                   confirmacion: str | None = None, correo: str | None = None,
                   telefono: str | None = None) -> str:
    """Paso 1 del asistente (RF-03). Crea o reemplaza al contador y regresa la clave de recuperación,
    que solo se muestra una vez."""
    nombre = (nombre or "").strip()
    if not nombre:
        raise ValueError(MSG_NOMBRE)
    validar_nueva(contrasena, confirmacion)
    clave = generar_clave_recuperacion()
    with con:
        con.execute(
            "INSERT INTO usuario_local (id, nombre, correo, telefono, hash_contrasena, "
            "hash_clave_recuperacion) VALUES (1, ?, ?, ?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET nombre = excluded.nombre, correo = excluded.correo, "
            "telefono = excluded.telefono, hash_contrasena = excluded.hash_contrasena, "
            "hash_clave_recuperacion = excluded.hash_clave_recuperacion",
            (nombre, _texto(correo), _texto(telefono), contrasenas.generar_hash(contrasena),
             contrasenas.generar_hash(normalizar_clave(clave))))
        con.execute("INSERT INTO bitacora (accion, detalles) VALUES ('ACCESO', ?)",
                    ("Se creó la contraseña del contador.",))
    _limpiar_intentos(con)
    return clave


# --- bloqueo por intentos ---------------------------------------------------------------
def segundos_bloqueo(con: sqlite3.Connection, ahora: datetime | None = None) -> int:
    hasta = configuracion.leer(con, _CLAVE_BLOQUEO, "")
    if not hasta:
        return 0
    restante = datetime.fromisoformat(hasta) - (ahora or datetime.now())
    return max(0, int(-(-restante.total_seconds() // 1)))  # redondeo hacia arriba


def _limpiar_intentos(con: sqlite3.Connection) -> None:
    configuracion.escribir(con, _CLAVE_INTENTOS, "0")
    configuracion.escribir(con, _CLAVE_BLOQUEO, "")


def _fallo(con: sqlite3.Connection, ahora: datetime, mensaje: str) -> Intento:
    intentos = int(configuracion.leer(con, _CLAVE_INTENTOS, "0") or 0) + 1
    if intentos >= INTENTOS_MAXIMOS:
        configuracion.escribir(con, _CLAVE_INTENTOS, "0")
        configuracion.escribir(con, _CLAVE_BLOQUEO, (ahora + DURACION_BLOQUEO).isoformat())
        with con:
            con.execute("INSERT INTO bitacora (accion, detalles) VALUES ('ACCESO', ?)",
                        (f"Acceso bloqueado 1 minuto tras {INTENTOS_MAXIMOS} intentos fallidos.",))
        segundos = int(DURACION_BLOQUEO.total_seconds())
        return Intento(False, MSG_BLOQUEO.format(segundos=segundos), segundos)
    configuracion.escribir(con, _CLAVE_INTENTOS, str(intentos))
    return Intento(False, mensaje)


def _bloqueado(con: sqlite3.Connection, ahora: datetime) -> Intento | None:
    segundos = segundos_bloqueo(con, ahora)
    return Intento(False, MSG_BLOQUEO.format(segundos=segundos), segundos) if segundos else None


def iniciar_sesion(con: sqlite3.Connection, contrasena: str,
                   ahora: datetime | None = None) -> Intento:
    """RF-01: compara con el hash guardado. 5 fallos seguidos bloquean 1 minuto."""
    ahora = ahora or datetime.now()
    if not contrasenas.hay_contrasena(con):
        return Intento(False, MSG_SIN_CONTADOR)
    bloqueo = _bloqueado(con, ahora)
    if bloqueo:
        return bloqueo
    if not contrasena:
        return Intento(False, MSG_VACIA)
    if not contrasenas.verificar_contador(con, contrasena):
        return _fallo(con, ahora, MSG_INCORRECTA)
    _limpiar_intentos(con)
    with con:
        con.execute("UPDATE usuario_local SET ultimo_acceso = ? WHERE id = 1",
                    (ahora.isoformat(timespec="seconds"),))
    return Intento(True)


def restablecer(con: sqlite3.Connection, clave: str, nueva: str, confirmacion: str,
                ahora: datetime | None = None) -> str:
    """Olvidó su contraseña: con la clave de recuperación pone una nueva y regresa otra clave de
    recuperación (la usada deja de servir). Los fallos cuentan para el bloqueo."""
    ahora = ahora or datetime.now()
    bloqueo = _bloqueado(con, ahora)
    if bloqueo:
        raise ValueError(bloqueo.mensaje)
    fila = con.execute("SELECT hash_clave_recuperacion FROM usuario_local WHERE id = 1").fetchone()
    if fila is None:
        raise ValueError(MSG_SIN_CONTADOR)
    validar_nueva(nueva, confirmacion)
    if not contrasenas.verificar_hash(normalizar_clave(clave), fila[0]):
        raise ValueError(_fallo(con, ahora, MSG_CLAVE).mensaje)
    otra = generar_clave_recuperacion()
    with con:
        con.execute("UPDATE usuario_local SET hash_contrasena = ?, hash_clave_recuperacion = ?, "
                    "ultimo_acceso = ? WHERE id = 1",
                    (contrasenas.generar_hash(nueva), contrasenas.generar_hash(normalizar_clave(otra)),
                     ahora.isoformat(timespec="seconds")))
        con.execute("INSERT INTO bitacora (accion, detalles) VALUES ('ACCESO', ?)",
                    ("Contraseña restablecida con la clave de recuperación.",))
    _limpiar_intentos(con)
    return otra


# --- perfil (RF-02) -----------------------------------------------------------------------
def actualizar_perfil(con: sqlite3.Connection, nombre: str, correo: str | None = None,
                      telefono: str | None = None) -> None:
    nombre = (nombre or "").strip()
    if not nombre:
        raise ValueError(MSG_NOMBRE)
    if config.PEDIR_CONTRASENA and not contrasenas.hay_contrasena(con):
        raise ValueError(MSG_SIN_CONTADOR)
    try:
        with con:
            # Sin contraseña el perfil puede no existir todavía: se crea con los hash vacíos.
            con.execute("INSERT INTO usuario_local (id, nombre, correo, telefono, hash_contrasena, "
                        "hash_clave_recuperacion) VALUES (1, ?, ?, ?, '', '') "
                        "ON CONFLICT(id) DO UPDATE SET nombre = excluded.nombre, "
                        "correo = excluded.correo, telefono = excluded.telefono",
                        (nombre, _texto(correo), _texto(telefono)))
    except sqlite3.Error as e:
        raise ValueError(MSG_FALLO_PERFIL) from e


def cambiar_contrasena(con: sqlite3.Connection, actual: str, nueva: str, confirmacion: str) -> None:
    if not contrasenas.verificar_contador(con, actual or ""):
        raise ValueError(MSG_ACTUAL)
    validar_nueva(nueva, confirmacion)
    try:
        with con:
            con.execute("UPDATE usuario_local SET hash_contrasena = ? WHERE id = 1",
                        (contrasenas.generar_hash(nueva),))
            con.execute("INSERT INTO bitacora (accion, detalles) VALUES ('ACCESO', ?)",
                        ("El contador cambió su contraseña.",))
    except sqlite3.Error as e:
        raise ValueError(MSG_FALLO_PERFIL) from e


def nueva_clave_recuperacion(con: sqlite3.Connection, actual: str) -> str:
    """Genera otra clave de recuperación (la anterior deja de servir). Pide la contraseña actual."""
    if not contrasenas.verificar_contador(con, actual or ""):
        raise ValueError(MSG_ACTUAL)
    clave = generar_clave_recuperacion()
    with con:
        con.execute("UPDATE usuario_local SET hash_clave_recuperacion = ? WHERE id = 1",
                    (contrasenas.generar_hash(normalizar_clave(clave)),))
        con.execute("INSERT INTO bitacora (accion, detalles) VALUES ('ACCESO', ?)",
                    ("Se generó una nueva clave de recuperación.",))
    return clave
