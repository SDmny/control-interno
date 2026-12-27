# PyInstaller: carpeta dist/ControlInterno con el programa y todo lo que necesita.
# Va en carpeta (no en un solo .exe) para que abra rápido y para que Qt quede como bibliotecas
# aparte, como pide su licencia LGPLv3 (ERS 3.4.1).
from pathlib import Path

RAIZ = Path(SPECPATH).parent
PAQUETE = RAIZ / "control_interno"

a = Analysis(
    [str(RAIZ / "main.py")],
    pathex=[str(RAIZ)],
    datas=[
        (str(PAQUETE / "ui" / "estilos.qss"), "control_interno/ui"),
        (str(PAQUETE / "ui" / "icono.png"), "control_interno/ui"),
        (str(PAQUETE / "db" / "migraciones" / "*.sql"), "control_interno/db/migraciones"),
        (str(RAIZ / "instalador" / "LICENCIAS.txt"), "."),
    ],
    # QtSvg: la flecha de las listas desplegables es un .svg.
    hiddenimports=["control_interno.db.migraciones", "PySide6.QtSvg"],
    excludes=["tkinter", "pytest", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtNetwork"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts,
    exclude_binaries=True,
    name="ControlInterno",
    icon=str(RAIZ / "instalador" / "icono.ico"),
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="ControlInterno", upx=False)
