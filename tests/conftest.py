import os
import tempfile

import pytest

from control_interno.db import abrir_bd, migrar

# Las pruebas de pantallas corren sin ventana visible.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# Respaldos automáticos y demás archivos del programa van a una carpeta temporal.
os.environ["CONTROL_INTERNO_DATOS"] = tempfile.mkdtemp(prefix="ci-pruebas-")


@pytest.fixture
def con():
    c = abrir_bd(":memory:")
    migrar(c)
    yield c
    c.close()


@pytest.fixture
def con_contrasena(monkeypatch):
    """RF-01 encendido. En la primera fase config.PEDIR_CONTRASENA está apagado, pero el código de
    acceso se conserva y se sigue probando."""
    from control_interno import config

    monkeypatch.setattr(config, "PEDIR_CONTRASENA", True)


@pytest.fixture(scope="session")
def qapp():
    from PySide6.QtWidgets import QApplication

    from control_interno.ui import tema

    app = QApplication.instance() or QApplication([])
    tema.aplicar(app)
    return app
