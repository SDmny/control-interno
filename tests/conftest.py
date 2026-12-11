import pytest

from control_interno.db import abrir_bd, migrar


@pytest.fixture
def con():
    c = abrir_bd(":memory:")
    migrar(c)
    yield c
    c.close()
