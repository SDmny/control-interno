"""Conexión a SQLite con los PRAGMA que pide la ERS (llaves foráneas y WAL)."""
import sqlite3
from pathlib import Path


def abrir_bd(ruta: Path | str) -> sqlite3.Connection:
    con = sqlite3.connect(str(ruta))
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    if str(ruta) != ":memory:":
        con.execute("PRAGMA journal_mode = WAL")
    return con
