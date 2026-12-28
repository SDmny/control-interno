"""RF-34: respaldos automáticos y manuales de la base, y su restauración.

Un respaldo es un archivo .ci-respaldo:

    MAGIA | largo del encabezado (4 bytes) | encabezado JSON | contenido

El contenido es la base SQLite (copiada con la API de respaldo en línea) comprimida con zlib y,
si el contador puso contraseña, cifrada con AES-GCM (llave derivada con scrypt). El encabezado
dice la versión del esquema, la fecha, la empresa, si va cifrado y la huella SHA-256 de la base;
al restaurar se revisa todo eso y además `PRAGMA integrity_check`.
"""
import hashlib
import json
import os
import secrets
import shutil
import sqlite3
import struct
import tempfile
import zlib
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from control_interno import NOMBRE_APP, __version__
from control_interno.config import carpeta_datos
from control_interno.db import migrar, version_disponible, version_esquema
from control_interno.repos import configuracion

EXTENSION = ".ci-respaldo"
FILTRO = f"Respaldos de Control Interno (*{EXTENSION})"
MAGIA = b"CONTROL-INTERNO\x00RESPALDO\x01"
FORMATO = 1

MSG_INVALIDO = ("El archivo seleccionado no es un respaldo válido de Control Interno. "
                "No se modificó la información.")
MSG_CARPETA = "No se puede escribir en la carpeta seleccionada. Elija otra."
MSG_CONTRASENA = "La contraseña del respaldo no es correcta. No se modificó la información."
MSG_PIDE_CONTRASENA = "Este respaldo está protegido con contraseña. Escríbala para restaurarlo."
MSG_VERSION_NUEVA = ("El respaldo se hizo con una versión más nueva de Control Interno. "
                     "Actualice el programa para restaurarlo. No se modificó la información.")
MSG_FALLO = "No se pudo crear el respaldo. Revise que la carpeta exista y tenga espacio."
MSG_SIN_CIFRADO = "No está disponible el cifrado en este equipo. Haga el respaldo sin contraseña."

TIPOS = {"AUTOMATICO": "Automático", "MANUAL": "Manual", "PREVIO": "Previo"}
FRECUENCIAS = {"SIEMPRE": "Cada vez que se cierra el programa",
               "DIARIO": "Al cerrar, una vez al día",
               "SEMANAL": "Al cerrar, una vez a la semana",
               "NUNCA": "Nunca (solo respaldos manuales)"}


class ErrorRespaldo(ValueError):
    """Mensaje listo para el contador."""


class FaltaContrasena(ErrorRespaldo):
    def __init__(self):
        super().__init__(MSG_PIDE_CONTRASENA)


@dataclass
class Restaurado:
    previo: Path        # respaldo de la base que había antes de restaurar
    info: dict          # encabezado del respaldo restaurado


# --- carpetas -----------------------------------------------------------------
def carpeta_automatica(con: sqlite3.Connection) -> Path:
    """Carpeta configurada en RF-35, o "Respaldos" junto a la base si no hay ninguna."""
    elegida = (configuracion.leer(con, "carpeta_respaldos", "") or "").strip()
    return Path(elegida) if elegida else carpeta_datos() / "Respaldos"


def validar_carpeta(carpeta: Path | str) -> Path:
    """La crea si hace falta y prueba que se pueda escribir en ella (RF-03, RF-34)."""
    carpeta = Path(carpeta)
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
        prueba = carpeta / f".prueba-{secrets.token_hex(4)}"
        prueba.write_bytes(b"ok")
        prueba.unlink()
    except OSError as e:
        raise ErrorRespaldo(MSG_CARPETA) from e
    return carpeta


def nombre_archivo(tipo: str, ahora: datetime) -> str:
    return f"control-interno-{tipo.lower()}-{ahora:%Y%m%d-%H%M%S}{EXTENSION}"


# --- crear --------------------------------------------------------------------
def _llave(contrasena: str, sal: bytes) -> bytes:
    return hashlib.scrypt(contrasena.encode(), salt=sal, n=2 ** 14, r=8, p=1, dklen=32)


def _aesgcm():
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError as e:  # pragma: no cover - cryptography viene en requirements
        raise ErrorRespaldo(MSG_SIN_CIFRADO) from e
    return AESGCM


def _copiar_bd(con: sqlite3.Connection) -> bytes:
    """Copia consistente de la base con la API de respaldo en línea de SQLite.

    Con una transacción abierta en la misma conexión la API se queda esperando para siempre,
    así que se rechaza: todo lo que guarda el programa se confirma con `with con:`.
    """
    if con.in_transaction:
        raise ErrorRespaldo(MSG_FALLO)
    carpeta = tempfile.mkdtemp(prefix="ci-respaldo-")
    try:
        ruta = Path(carpeta) / "copia.db"
        destino = sqlite3.connect(ruta)
        try:
            con.backup(destino)
            destino.execute("PRAGMA journal_mode = DELETE")  # un solo archivo, sin -wal
        finally:
            destino.close()
        return ruta.read_bytes()
    finally:
        shutil.rmtree(carpeta, ignore_errors=True)


def _empresa(con: sqlite3.Connection) -> str:
    try:
        fila = con.execute("SELECT nombre FROM empresa WHERE id_empresa = 1").fetchone()
    except sqlite3.Error:
        return ""
    return fila[0] if fila else ""


def crear(con: sqlite3.Connection, carpeta: Path | str, tipo: str = "MANUAL",
          contrasena: str | None = None, ahora: datetime | None = None) -> Path:
    """Escribe un respaldo en la carpeta, lo anota en historial_respaldos y regresa su ruta."""
    if tipo not in TIPOS:
        raise ValueError(f"Tipo de respaldo no válido: {tipo}")
    ahora = ahora or datetime.now()
    carpeta = validar_carpeta(carpeta)
    try:
        bd = _copiar_bd(con)
    except sqlite3.Error as e:
        raise ErrorRespaldo(MSG_FALLO) from e
    info = {
        "formato": FORMATO, "app": NOMBRE_APP, "version_app": __version__,
        "version_esquema": version_esquema(con), "fecha": ahora.isoformat(timespec="seconds"),
        "tipo": tipo, "empresa": _empresa(con), "cifrado": bool(contrasena),
        "sha256": hashlib.sha256(bd).hexdigest(), "tamano_bd": len(bd),
    }
    contenido = zlib.compress(bd, 6)
    if contrasena:
        sal, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
        info.update(sal=sal.hex(), nonce=nonce.hex())
    encabezado = json.dumps(info, ensure_ascii=False).encode()
    if contrasena:
        contenido = _aesgcm()(_llave(contrasena, sal)).encrypt(nonce, contenido, encabezado)

    ruta = carpeta / nombre_archivo(tipo, ahora)
    n = 2
    while ruta.exists():  # dos respaldos en el mismo segundo
        ruta = carpeta / nombre_archivo(tipo, ahora).replace(EXTENSION, f"-{n}{EXTENSION}")
        n += 1
    temporal = ruta.with_suffix(".tmp")
    try:
        with open(temporal, "wb") as f:
            f.write(MAGIA + struct.pack(">I", len(encabezado)) + encabezado + contenido)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temporal, ruta)
    except OSError as e:
        temporal.unlink(missing_ok=True)
        raise ErrorRespaldo(MSG_FALLO) from e
    with con:
        con.execute("INSERT INTO historial_respaldos (fecha, ruta, tipo, tamano) VALUES (?, ?, ?, ?)",
                    (ahora.strftime("%Y-%m-%d %H:%M:%S"), str(ruta), tipo, ruta.stat().st_size))
    return ruta


# --- leer y verificar -----------------------------------------------------------
def _partes(ruta: Path | str) -> tuple[dict, bytes, bytes]:
    try:
        datos = Path(ruta).read_bytes()
    except OSError as e:
        raise ErrorRespaldo(MSG_INVALIDO) from e
    if not datos.startswith(MAGIA) or len(datos) < len(MAGIA) + 4:
        raise ErrorRespaldo(MSG_INVALIDO)
    inicio = len(MAGIA) + 4
    (largo,) = struct.unpack(">I", datos[len(MAGIA):inicio])
    encabezado = datos[inicio:inicio + largo]
    try:
        info = json.loads(encabezado.decode())
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise ErrorRespaldo(MSG_INVALIDO) from e
    if not isinstance(info, dict) or info.get("formato") != FORMATO:
        raise ErrorRespaldo(MSG_INVALIDO)
    return info, encabezado, datos[inicio + largo:]


def leer_info(ruta: Path | str) -> dict:
    """Encabezado del respaldo (fecha, empresa, si va cifrado…). Lanza ErrorRespaldo si no es válido."""
    return _partes(ruta)[0]


def extraer(ruta: Path | str, contrasena: str | None = None) -> bytes:
    """Regresa la base contenida en el respaldo, ya verificada."""
    info, encabezado, contenido = _partes(ruta)
    if info.get("cifrado"):
        if not contrasena:
            raise FaltaContrasena()
        try:
            llave = _llave(contrasena, bytes.fromhex(info["sal"]))
            contenido = _aesgcm()(llave).decrypt(bytes.fromhex(info["nonce"]), contenido, encabezado)
        except ErrorRespaldo:
            raise
        except Exception as e:  # InvalidTag: contraseña equivocada o archivo alterado
            raise ErrorRespaldo(MSG_CONTRASENA) from e
    try:
        bd = zlib.decompress(contenido)
    except zlib.error as e:
        raise ErrorRespaldo(MSG_INVALIDO) from e
    if hashlib.sha256(bd).hexdigest() != info.get("sha256"):
        raise ErrorRespaldo(MSG_INVALIDO)
    if int(info.get("version_esquema", 0)) > version_disponible():
        raise ErrorRespaldo(MSG_VERSION_NUEVA)
    _verificar_bd(bd, int(info.get("version_esquema", 0)))
    return bd


def _verificar_bd(bd: bytes, version: int) -> None:
    carpeta = tempfile.mkdtemp(prefix="ci-verifica-")
    try:
        ruta = Path(carpeta) / "verifica.db"
        ruta.write_bytes(bd)
        prueba = sqlite3.connect(ruta)
        try:
            ok = prueba.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            tablas = {f[0] for f in prueba.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            guardada = prueba.execute(
                "SELECT valor FROM configuracion_sistema WHERE clave = 'version_esquema'").fetchone()
        except sqlite3.Error as e:
            raise ErrorRespaldo(MSG_INVALIDO) from e
        finally:
            prueba.close()
        necesarias = {"configuracion_sistema", "empresa", "sucursal", "turno", "bitacora"}
        if not ok or not necesarias <= tablas or guardada is None or int(guardada[0]) != version:
            raise ErrorRespaldo(MSG_INVALIDO)
    finally:
        shutil.rmtree(carpeta, ignore_errors=True)


# --- restaurar ------------------------------------------------------------------
def restaurar(con: sqlite3.Connection, ruta: Path | str, contrasena: str | None = None,
              carpeta_previo: Path | str | None = None, ahora: datetime | None = None) -> Restaurado:
    """Verifica el archivo, respalda la base actual (PREVIO) y reemplaza su contenido.

    Si el archivo no es válido no se toca nada. El respaldo previo y la restauración quedan
    anotados en la base ya restaurada (historial y bitácora).
    """
    ahora = ahora or datetime.now()
    bd = extraer(ruta, contrasena)
    info = leer_info(ruta)
    previo = crear(con, carpeta_previo or carpeta_automatica(con), "PREVIO", ahora=ahora)
    previo_fila = con.execute("SELECT fecha, ruta, tipo, tamano FROM historial_respaldos "
                              "WHERE ruta = ?", (str(previo),)).fetchone()
    # RF-01: un respaldo de antes de crear la contraseña no debe dejar el programa sin ella.
    # Lo mismo con el asistente de primer uso ya terminado (RF-03).
    contador = con.execute("SELECT * FROM usuario_local WHERE id = 1").fetchone()
    asistente = con.execute("SELECT clave, valor FROM configuracion_sistema "
                            "WHERE clave IN ('asistente_paso', 'asistente_completo')").fetchall()

    carpeta = tempfile.mkdtemp(prefix="ci-restaura-")
    try:
        temporal = Path(carpeta) / "restaura.db"
        temporal.write_bytes(bd)
        origen = sqlite3.connect(temporal)
        try:
            origen.backup(con)
        finally:
            origen.close()
    finally:
        shutil.rmtree(carpeta, ignore_errors=True)
    con.execute("PRAGMA foreign_keys = ON")
    migrar(con)
    with con:
        if contador is not None and con.execute(
                "SELECT 1 FROM usuario_local WHERE id = 1 AND hash_contrasena <> ''"
                ).fetchone() is None:
            con.execute(f"INSERT OR REPLACE INTO usuario_local ({', '.join(contador.keys())}) "
                        f"VALUES ({', '.join('?' * len(contador.keys()))})", tuple(contador))
        for clave, valor in asistente:
            con.execute("INSERT OR IGNORE INTO configuracion_sistema (clave, valor) VALUES (?, ?)",
                        (clave, valor))
        con.execute("INSERT INTO historial_respaldos (fecha, ruta, tipo, tamano) VALUES (?, ?, ?, ?)",
                    tuple(previo_fila))
        con.execute("INSERT INTO bitacora (accion, detalles) VALUES ('RESTAURACION', ?)",
                    (f"Se restauró {Path(ruta).name} (respaldo del {info.get('fecha', '?')}). "
                     f"Base anterior guardada en {previo}",))
    return Restaurado(previo, info)


# --- automáticos ------------------------------------------------------------------
def ultimo(con: sqlite3.Connection, *tipos: str) -> sqlite3.Row | None:
    marcas = ",".join("?" * len(tipos))
    return con.execute(f"SELECT * FROM historial_respaldos WHERE tipo IN ({marcas}) "
                       "ORDER BY fecha DESC, id DESC LIMIT 1", tipos).fetchone()


def toca_automatico(con: sqlite3.Connection, ahora: datetime | None = None) -> bool:
    ahora = ahora or datetime.now()
    frecuencia = configuracion.leer(con, "frecuencia_respaldo", "DIARIO")
    if frecuencia == "NUNCA":
        return False
    if frecuencia == "SIEMPRE":
        return True
    anterior = ultimo(con, "AUTOMATICO")
    if anterior is None:
        return True
    fecha = datetime.fromisoformat(anterior["fecha"]).date()
    if frecuencia == "SEMANAL":
        return ahora.date() - fecha >= timedelta(days=7)
    return fecha != ahora.date()


def automatico(con: sqlite3.Connection, ahora: datetime | None = None) -> Path | None:
    """Al cerrar el programa (RF-34). None si no tocaba según la frecuencia."""
    if not toca_automatico(con, ahora):
        return None
    ruta = crear(con, carpeta_automatica(con), "AUTOMATICO", ahora=ahora)
    depurar(con)
    return ruta


def depurar(con: sqlite3.Connection) -> int:
    """Deja solo los últimos N respaldos automáticos (RF-35). Regresa cuántos quitó."""
    conservar = int(configuracion.leer(con, "respaldos_a_conservar", "30"))
    sobrantes = con.execute(
        "SELECT id, ruta FROM historial_respaldos WHERE tipo = 'AUTOMATICO' "
        "ORDER BY fecha DESC, id DESC LIMIT -1 OFFSET ?", (conservar,)).fetchall()
    for fila in sobrantes:
        ruta = Path(fila["ruta"])
        if ruta.suffix == EXTENSION:
            try:
                ruta.unlink(missing_ok=True)
            except OSError:
                continue  # se intentará la próxima vez
        with con:
            con.execute("DELETE FROM historial_respaldos WHERE id = ?", (fila["id"],))
    return len(sobrantes)


def listar(con: sqlite3.Connection) -> list[sqlite3.Row]:
    return con.execute("SELECT * FROM historial_respaldos ORDER BY fecha DESC, id DESC").fetchall()


def dias_sin_respaldo_externo(con: sqlite3.Connection, hoy: date | None = None) -> int | None:
    """Días desde el último respaldo manual (el que se lleva fuera del equipo). None = nunca."""
    hoy = hoy or date.today()
    fila = ultimo(con, "MANUAL")
    if fila is None:
        return None
    return (hoy - datetime.fromisoformat(fila["fecha"]).date()).days


def aviso_externo(con: sqlite3.Connection, hoy: date | None = None) -> str:
    """Texto para la barra de estado si hace más de N días (7) sin respaldo fuera del equipo."""
    limite = int(configuracion.leer(con, "dias_aviso_respaldo_externo", "7"))
    dias = dias_sin_respaldo_externo(con, hoy)
    if dias is None:
        return "Aún no hay un respaldo fuera del equipo (Respaldos › Respaldar ahora)."
    if dias > limite:
        return f"Hace {dias} días que no respalda fuera del equipo."
    return ""
