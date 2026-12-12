import os

import pytest

from control_interno.db import abrir_bd, migrar

# Las pruebas de pantallas corren sin ventana visible.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def con():
    c = abrir_bd(":memory:")
    migrar(c)
    yield c
    c.close()


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication

    from control_interno.ui import tema

    app = QApplication.instance() or QApplication([])
    tema.aplicar(app)
    return app
