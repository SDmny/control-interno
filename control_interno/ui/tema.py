"""Paleta y hoja de estilos. Los colores solo se definen aquí (ERS 3.3.5)."""
import tempfile
from importlib import resources
from pathlib import Path

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

COLORES = {
    # Marca
    "ciruela": "#6B2A5F",
    "ciruela_oscuro": "#3E1638",
    "ciruela_claro": "#F3E6F0",
    "turquesa": "#30C9C0",
    "turquesa_oscuro": "#0E7C78",
    "turquesa_claro": "#DDF7F5",
    "texto": "#2B2330",
    "fondo": "#FFFFFF",
    # Neutros (la mayor parte de la pantalla)
    "fondo_suave": "#FAF8FA",
    "borde": "#E9E3E8",
    "texto_suave": "#6F6572",
    # Estados (fuera de la marca a propósito)
    "cuadra": "#1E7B34",
    "faltante": "#B3261E",
    "sobrante": "#1D5FB4",
}


_FLECHA = ('<svg xmlns="http://www.w3.org/2000/svg" width="10" height="6" viewBox="0 0 10 6">'
           '<path d="M1 1l4 4 4-4" fill="none" stroke="{color}" stroke-width="1.6" '
           'stroke-linecap="round" stroke-linejoin="round"/></svg>')


def _icono_flecha() -> str:
    """Flecha de las listas desplegables, dibujada con el color del tema (QSS pide un archivo)."""
    ruta = Path(tempfile.gettempdir()) / "control_interno_flecha.svg"
    ruta.write_text(_FLECHA.format(color=COLORES["texto_suave"]), encoding="utf-8")
    return ruta.as_posix()


def hoja_estilos() -> str:
    """Lee estilos.qss y cambia los @nombre por su color."""
    qss = resources.files("control_interno.ui").joinpath("estilos.qss").read_text(encoding="utf-8")
    qss = qss.replace("@icono_flecha", _icono_flecha())
    # Primero los nombres largos para que @ciruela no pise a @ciruela_oscuro.
    for nombre in sorted(COLORES, key=len, reverse=True):
        qss = qss.replace(f"@{nombre}", COLORES[nombre])
    return qss


def aplicar(app: QApplication) -> None:
    app.setStyle("Fusion")
    fuente = QFont("Segoe UI", 10)
    app.setFont(fuente)

    paleta = QPalette()
    paleta.setColor(QPalette.Window, QColor(COLORES["fondo_suave"]))
    paleta.setColor(QPalette.WindowText, QColor(COLORES["texto"]))
    paleta.setColor(QPalette.Base, QColor(COLORES["fondo"]))
    paleta.setColor(QPalette.AlternateBase, QColor(COLORES["ciruela_claro"]))
    paleta.setColor(QPalette.Text, QColor(COLORES["texto"]))
    paleta.setColor(QPalette.Button, QColor(COLORES["fondo"]))
    paleta.setColor(QPalette.ButtonText, QColor(COLORES["texto"]))
    paleta.setColor(QPalette.Highlight, QColor(COLORES["ciruela_claro"]))
    paleta.setColor(QPalette.HighlightedText, QColor(COLORES["texto"]))
    paleta.setColor(QPalette.Link, QColor(COLORES["turquesa_oscuro"]))
    app.setPalette(paleta)

    app.setStyleSheet(hoja_estilos())
