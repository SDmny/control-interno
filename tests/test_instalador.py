"""Lo que se agregó para entregar: errores sin atrapar, autoprueba, progreso e instalador."""
import errno
from pathlib import Path

import pytest
from PySide6.QtWidgets import QMessageBox

from control_interno import autoprueba
from control_interno.ui import errores

RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture
def avisos(monkeypatch, tmp_path, qapp):
    monkeypatch.setenv("CONTROL_INTERNO_DATOS", str(tmp_path))
    textos = []
    monkeypatch.setattr(QMessageBox, "warning", lambda _p, _t, texto: textos.append(texto))
    return textos


def _atender(error):
    try:
        raise error
    except Exception as e:  # noqa: BLE001
        errores.atender(type(e), e, e.__traceback__)


def test_error_inesperado_avisa_y_queda_en_el_registro(avisos, tmp_path):
    _atender(RuntimeError("algo raro"))
    assert "se conserva" in avisos[0]
    registro = (tmp_path / "errores.log").read_text(encoding="utf-8")
    assert "RuntimeError: algo raro" in registro and "Traceback" in registro


def test_archivo_abierto_en_excel_dice_que_hacer(avisos):
    _atender(PermissionError(errno.EACCES, "denegado", "C:/Datos/Cortes 2026.xlsx"))
    assert avisos == ["No se pudo guardar el archivo «Cortes 2026.xlsx». Si está abierto en Excel "
                      "o Word, ciérrelo e intente de nuevo."]


def test_autoprueba_pasa_y_no_toca_la_base_del_contador(qapp, tmp_path, monkeypatch):
    datos = tmp_path / "datos"
    monkeypatch.setenv("CONTROL_INTERNO_DATOS", str(datos))
    salida = tmp_path / "resultado.txt"
    assert autoprueba.correr(["x", "--autoprueba", str(salida)]) == 0, salida.read_text("utf-8")
    assert "RESULTADO: BIEN" in salida.read_text("utf-8")
    assert not datos.exists()


def test_el_empaquetado_incluye_todos_los_datos_del_paquete():
    """Un archivo nuevo que no sea .py debe agregarse también al .spec."""
    spec = (RAIZ / "instalador" / "ControlInterno.spec").read_text("utf-8")
    for archivo in (RAIZ / "control_interno").rglob("*"):
        if archivo.is_file() and archivo.suffix not in (".py", ".pyc"):
            assert (f'"{archivo.name}"' in spec) or (f'"*{archivo.suffix}"' in spec), archivo.name
