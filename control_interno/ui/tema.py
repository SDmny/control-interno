"""Paleta y hoja de estilos. Los colores solo se definen aquí (ERS 3.3.5)."""
import tempfile
from importlib import resources
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPalette, QPen, QPixmap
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
    "error_claro": "#FBE9E8",   # fondo de una celda con dato inválido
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


def icono_app() -> QIcon:
    """Ícono del programa (lo genera instalador/crear_icono.py)."""
    pix = QPixmap()
    pix.loadFromData(resources.files("control_interno.ui").joinpath("icono.png").read_bytes())
    return QIcon(pix)


def icono_vista(tabla: bool) -> QIcon:
    """Ícono del botón de vista. tabla=True: cuadrícula (tabla completa);
    False: lista con panel a la derecha (formulario al lado)."""
    escala = 2
    lado = 20
    pix = QPixmap(lado * escala, lado * escala)
    pix.setDevicePixelRatio(escala)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    pluma = QPen(QColor(COLORES["turquesa_oscuro"]), 1.6)
    p.setPen(pluma)
    marco = QRectF(2.5, 3.5, 15, 13)
    p.drawRoundedRect(marco, 2, 2)
    if tabla:
        for y in (7.8, 12.1):
            p.drawLine(2.5, y, 17.5, y)
        for x in (7.5, 12.5):
            p.drawLine(x, 3.5, x, 16.5)
    else:
        p.drawLine(11.5, 3.5, 11.5, 16.5)
        p.fillRect(QRectF(11.5, 3.5, 6, 13), QColor(COLORES["turquesa_claro"]))
        p.drawRoundedRect(marco, 2, 2)
        p.drawLine(11.5, 3.5, 11.5, 16.5)
        for y in (7, 10, 13):
            p.drawLine(4.5, y, 9.5, y)
    p.end()
    return QIcon(pix)


def _lienzo_icono():
    escala, lado = 2, 20
    pix = QPixmap(lado * escala, lado * escala)
    pix.setDevicePixelRatio(escala)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor(COLORES["turquesa_oscuro"]), 1.6))
    return pix, p


def icono_grafica() -> QIcon:
    """Tres barras sobre una base: panel de gráficas."""
    pix, p = _lienzo_icono()
    p.drawLine(2.5, 17, 17.5, 17)
    for x, alto in ((4.5, 6), (9, 11), (13.5, 8)):
        p.fillRect(QRectF(x, 16 - alto, 3, alto), QColor(COLORES["turquesa_oscuro"]))
    p.end()
    return QIcon(pix)


def icono_historial() -> QIcon:
    """Hoja con renglones: documentos generados."""
    pix, p = _lienzo_icono()
    p.drawRoundedRect(QRectF(4, 2.5, 12, 15), 1.5, 1.5)
    for y in (7, 10, 13):
        p.drawLine(6.5, y, 13.5, y)
    p.end()
    return QIcon(pix)
