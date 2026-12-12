"""Renglones de llenado libre del informe (cuentas por cobrar, sueldos, ...)."""
import sqlite3


def listar(con: sqlite3.Connection, periodo: str, seccion: str) -> list[sqlite3.Row]:
    return con.execute(
        "SELECT concepto, importe, nota FROM dato_reporte "
        "WHERE periodo = ? AND seccion = ? ORDER BY orden, id",
        (periodo, seccion),
    ).fetchall()


def reemplazar(con: sqlite3.Connection, periodo: str, seccion: str,
               renglones: list[tuple[str, int | None, str | None]]) -> None:
    """Guarda la tabla completa de una sección (lo que el contador tiene en pantalla)."""
    with con:
        con.execute("DELETE FROM dato_reporte WHERE periodo = ? AND seccion = ?", (periodo, seccion))
        con.executemany(
            "INSERT INTO dato_reporte (periodo, seccion, orden, concepto, importe, nota) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            [(periodo, seccion, i, c, imp, nota) for i, (c, imp, nota) in enumerate(renglones)
             if c and c.strip()],
        )


def copiar_de(con: sqlite3.Connection, origen: str, destino: str, seccion: str) -> int:
    """Copia los renglones del mes anterior para no capturar todo otra vez."""
    filas = [(f["concepto"], f["importe"], f["nota"]) for f in listar(con, origen, seccion)]
    if filas:
        reemplazar(con, destino, seccion, filas)
    return len(filas)
