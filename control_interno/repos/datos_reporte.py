"""Renglones de llenado del informe (RF-31): cuentas por cobrar y por pagar, sueldos, otros.

Cada renglón queda ligado a un periodo (AAAA-MM) y a una sección (ver informes/secciones.py).
"""
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime

from control_interno.servicios.dinero import a_centavos

MSG_OBLIGATORIO = "Campo obligatorio: escriba el concepto del renglón."
MSG_IMPORTE = "Ingrese un importe válido igual o mayor a cero."
MSG_FECHA = "Ingrese una fecha válida (dd/mm/aaaa)."


@dataclass
class Renglon:
    concepto: str
    importe: int | None = None  # centavos
    nota: str | None = None
    fecha: str | None = None    # AAAA-MM-DD


@dataclass(frozen=True)
class ErrorCampo:
    fila: int    # índice del renglón en lo que se mandó a validar
    campo: str   # "concepto" | "importe" | "fecha"
    mensaje: str


def periodo(anio: int, mes: int) -> str:
    return f"{anio:04d}-{mes:02d}"


def periodo_anterior(texto: str) -> str:
    anio, mes = int(texto[:4]), int(texto[5:7])
    return periodo(anio - 1, 12) if mes == 1 else periodo(anio, mes - 1)


def fecha_desde_texto(texto: str) -> str:
    """'5/9/2026' o '2026-09-05' -> '2026-09-05'. ValueError si no es fecha."""
    texto = texto.strip()
    for formato in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d/%m/%y"):
        try:
            return datetime.strptime(texto, formato).date().isoformat()
        except ValueError:
            continue
    raise ValueError(MSG_FECHA)


def fecha_a_texto(iso: str | None) -> str:
    return "" if not iso else date.fromisoformat(iso).strftime("%d/%m/%Y")


def importe_a_texto(centavos: int | None) -> str:
    if centavos is None:
        return ""
    signo = "-" if centavos < 0 else ""
    pesos, cent = divmod(abs(centavos), 100)
    return f"{signo}{pesos:,}.{cent:02d}"


def validar(filas: list[dict[str, str]]) -> tuple[list[Renglon], list[ErrorCampo]]:
    """Convierte lo que el contador escribió (textos) en renglones.

    Los renglones vacíos se ignoran. Un renglón con importe, fecha o nota pero sin concepto
    es un error (campo obligatorio). Regresa (renglones, errores); con errores no se guarda.
    """
    renglones, errores = [], []
    for i, fila in enumerate(filas):
        textos = {k: (fila.get(k) or "").strip() for k in ("concepto", "importe", "nota", "fecha")}
        if not any(textos.values()):
            continue
        if not textos["concepto"]:
            errores.append(ErrorCampo(i, "concepto", MSG_OBLIGATORIO))
        importe = None
        if textos["importe"]:
            try:
                importe = a_centavos(textos["importe"])
                if importe < 0:
                    raise ValueError
            except ValueError:
                errores.append(ErrorCampo(i, "importe", MSG_IMPORTE))
        fecha = None
        if textos["fecha"]:
            try:
                fecha = fecha_desde_texto(textos["fecha"])
            except ValueError:
                errores.append(ErrorCampo(i, "fecha", MSG_FECHA))
        renglones.append(Renglon(textos["concepto"], importe, textos["nota"] or None, fecha))
    return renglones, errores


def listar(con: sqlite3.Connection, periodo: str, seccion: str) -> list[sqlite3.Row]:
    return con.execute(
        "SELECT concepto, importe, nota, fecha FROM dato_reporte "
        "WHERE periodo = ? AND seccion = ? ORDER BY orden, id",
        (periodo, seccion),
    ).fetchall()


def _como_renglon(r) -> Renglon:
    if isinstance(r, Renglon):
        return r
    concepto, importe, nota, *resto = r
    return Renglon(concepto, importe, nota, resto[0] if resto else None)


def _reemplazar(con: sqlite3.Connection, periodo: str, seccion: str, renglones: list) -> None:
    filas = [_como_renglon(r) for r in renglones]
    con.execute("DELETE FROM dato_reporte WHERE periodo = ? AND seccion = ?", (periodo, seccion))
    con.executemany(
        "INSERT INTO dato_reporte (periodo, seccion, orden, concepto, importe, nota, fecha) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(periodo, seccion, i, r.concepto.strip(), r.importe, r.nota, r.fecha)
         for i, r in enumerate(filas) if r.concepto and r.concepto.strip()],
    )


def reemplazar(con: sqlite3.Connection, periodo: str, seccion: str, renglones: list) -> None:
    """Guarda la tabla completa de una sección (lo que el contador tiene en pantalla).

    Acepta Renglon o tuplas (concepto, importe, nota[, fecha]). Todo en una transacción.
    """
    with con:
        _reemplazar(con, periodo, seccion, renglones)


def guardar_secciones(con: sqlite3.Connection, periodo: str, secciones: dict[str, list]) -> None:
    """Guarda varias secciones a la vez: si una falla no se guarda ninguna."""
    with con:
        for seccion, renglones in secciones.items():
            _reemplazar(con, periodo, seccion, renglones)


def copiar_de(con: sqlite3.Connection, origen: str, destino: str, seccion: str) -> int:
    """Copia los renglones del mes anterior para no capturar todo otra vez."""
    filas = [Renglon(f["concepto"], f["importe"], f["nota"], f["fecha"]) for f in listar(con, origen, seccion)]
    if filas:
        reemplazar(con, destino, seccion, filas)
    return len(filas)


def secciones_con_datos(con: sqlite3.Connection, periodo: str) -> dict[str, int]:
    """Cuántos renglones tiene capturados cada sección en el periodo."""
    return {f[0]: f[1] for f in con.execute(
        "SELECT seccion, COUNT(*) FROM dato_reporte WHERE periodo = ? GROUP BY seccion", (periodo,))}
