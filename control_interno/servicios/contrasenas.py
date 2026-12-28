"""Contraseñas con scrypt (biblioteca estándar).

Formato guardado: "scrypt$n$r$p$sal_hex$hash_hex". El bloque G (RF-01) usa estas mismas
funciones para la contraseña del contador y la clave de recuperación.
"""
import hashlib
import hmac
import secrets
import sqlite3

_N, _R, _P = 2 ** 14, 8, 1


def generar_hash(contrasena: str) -> str:
    sal = secrets.token_bytes(16)
    clave = hashlib.scrypt(contrasena.encode(), salt=sal, n=_N, r=_R, p=_P, dklen=32)
    return f"scrypt${_N}${_R}${_P}${sal.hex()}${clave.hex()}"


def verificar_hash(contrasena: str, guardado: str) -> bool:
    try:
        nombre, n, r, p, sal, clave = guardado.split("$")
        if nombre != "scrypt":
            return False
        calculada = hashlib.scrypt(contrasena.encode(), salt=bytes.fromhex(sal), n=int(n),
                                   r=int(r), p=int(p), dklen=len(bytes.fromhex(clave)))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(calculada.hex(), clave)


def hay_contrasena(con: sqlite3.Connection) -> bool:
    """¿Ya se creó la contraseña del contador? (RF-01 / RF-03)

    El perfil puede existir sin contraseña (hash vacío) si se guardó con PEDIR_CONTRASENA apagado.
    """
    return con.execute("SELECT 1 FROM usuario_local WHERE id = 1 AND hash_contrasena <> ''"
                       ).fetchone() is not None


def verificar_contador(con: sqlite3.Connection, contrasena: str) -> bool:
    fila = con.execute("SELECT hash_contrasena FROM usuario_local WHERE id = 1").fetchone()
    return fila is not None and verificar_hash(contrasena, fila[0])
