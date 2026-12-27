"""Dibuja el ícono del programa con la paleta (python instalador/crear_icono.py).

Escribe control_interno/ui/icono.png (ventanas) e instalador/icono.ico (.exe e instalador).
Solo hace falta correrlo si cambia el diseño; los dos archivos están en el repo.
"""
import os
import struct
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from PySide6.QtCore import QBuffer, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter  # noqa: E402

from control_interno.ui.tema import COLORES  # noqa: E402

TAMANOS = (16, 24, 32, 48, 64, 128, 256)


def dibujar(lado: int) -> bytes:
    """Cuadro ciruela con tres barras y su línea base. Regresa el PNG."""
    img = QImage(lado, lado, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(lado / 64, lado / 64)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(COLORES["ciruela"]))
    p.drawRoundedRect(QRectF(2, 2, 60, 60), 13, 13)
    for x, alto, color in ((14, 14, "turquesa_claro"), (27, 24, "turquesa_claro"), (40, 33, "turquesa")):
        p.setBrush(QColor(COLORES[color]))
        p.drawRoundedRect(QRectF(x, 46 - alto, 10, alto), 2, 2)
    p.setBrush(QColor(COLORES["fondo"]))
    p.drawRoundedRect(QRectF(12, 49, 40, 4), 2, 2)
    p.end()
    memoria = QBuffer()
    memoria.open(QBuffer.WriteOnly)
    img.save(memoria, "PNG")
    return bytes(memoria.data())


def ico(imagenes: dict[int, bytes]) -> bytes:
    """Archivo .ico con una imagen PNG por tamaño."""
    inicio = 6 + 16 * len(imagenes)
    entradas, datos = b"", b""
    for lado, png in imagenes.items():
        entradas += struct.pack("<BBBBHHII", lado % 256, lado % 256, 0, 0, 1, 32, len(png),
                                inicio + len(datos))
        datos += png
    return struct.pack("<HHH", 0, 1, len(imagenes)) + entradas + datos


if __name__ == "__main__":
    app = QGuiApplication([])
    (RAIZ / "control_interno" / "ui" / "icono.png").write_bytes(dibujar(256))
    (RAIZ / "instalador" / "icono.ico").write_bytes(ico({n: dibujar(n) for n in TAMANOS}))
