import sqlite3


def leer(con: sqlite3.Connection, clave: str, defecto: str | None = None) -> str | None:
    fila = con.execute(
        "SELECT valor FROM configuracion_sistema WHERE clave = ?", (clave,)
    ).fetchone()
    return fila["valor"] if fila else defecto


def escribir(con: sqlite3.Connection, clave: str, valor: str) -> None:
    with con:
        con.execute(
            "INSERT INTO configuracion_sistema (clave, valor) VALUES (?, ?) "
            "ON CONFLICT(clave) DO UPDATE SET valor=excluded.valor, "
            "fecha_actualizacion=CURRENT_TIMESTAMP",
            (clave, valor),
        )
