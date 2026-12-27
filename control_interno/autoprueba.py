"""Autoprueba del programa ya empaquetado: ControlInterno.exe --autoprueba resultado.txt

Al empaquetar pueden faltar archivos (migraciones, estilos, plantillas) que en desarrollo sí
están. Esto recorre lo que depende de ellos con una base temporal: nunca abre ni modifica la
base del contador. Regresa 0 si todo pasó; el detalle queda en el archivo indicado.
"""
import os
import sys
import tempfile
import time
import traceback
from datetime import date
from pathlib import Path

# ERS 3.1.1: la ventana debe caber en 1366 × 768, menos el título y la barra de tareas.
ANCHO_UTIL, ALTO_UTIL = 1366, 690


def correr(argv: list[str]) -> int:
    i = argv.index("--autoprueba")
    salida = Path(argv[i + 1]).absolute() if len(argv) > i + 1 else None
    anterior = os.environ.get("CONTROL_INTERNO_DATOS")
    with tempfile.TemporaryDirectory(prefix="ci-autoprueba-", ignore_cleanup_errors=True) as carpeta:
        os.environ["CONTROL_INTERNO_DATOS"] = carpeta
        try:
            lineas, bien = _pasos(Path(carpeta))
        finally:
            if anterior is None:
                del os.environ["CONTROL_INTERNO_DATOS"]
            else:
                os.environ["CONTROL_INTERNO_DATOS"] = anterior
    texto = "\n".join([*lineas, "RESULTADO: " + ("BIEN" if bien else "CON FALLAS")]) + "\n"
    if salida:
        salida.write_text(texto, encoding="utf-8")
    if sys.stdout is not None:
        print(texto)
    return 0 if bien else 1


def _pasos(carpeta: Path) -> tuple[list[str], bool]:
    from PySide6.QtGui import QFontDatabase
    from PySide6.QtWidgets import QApplication

    from control_interno import __version__
    from control_interno.config import ruta_bd
    from control_interno.db import abrir_bd, migrar
    from control_interno.importacion import proceso
    from control_interno.informes import exportar_excel, informe_financiero
    from control_interno.repos import cajeros, cortes, empresa, sucursales, turnos
    from control_interno.servicios import acceso, primer_uso, respaldos
    from control_interno.ui import tema
    from control_interno.ui.acceso import DialogoAcceso
    from control_interno.ui.ventana_principal import VentanaPrincipal

    hoy = date.today()
    app = QApplication.instance() or QApplication(sys.argv[:1])
    con = abrir_bd(ruta_bd())

    def base():
        return f"esquema {migrar(con)}"

    def captura():
        acceso.crear_contador(con, "Autoprueba", "prueba123")
        empresa.guardar(con, "Empresa de autoprueba")
        suc = sucursales.crear(con, "Suc 1", clave="101")
        turnos.crear_en_varias(con, [suc], "Matutino")
        cajeros.crear(con, "Cajero de prueba", suc)
        turno = con.execute("SELECT id_turno FROM turno").fetchone()[0]
        cajero = con.execute("SELECT id_cajero FROM cajero").fetchone()[0]
        cortes.guardar(con, cortes.DatosCorte(suc, turno, hoy, cajero, ventas=100_000,
                                              efectivo=99_000))
        primer_uso.terminar(con)

    def ventanas():
        app.setWindowIcon(tema.icono_app())
        tema.aplicar(app)
        if app.windowIcon().isNull():
            raise RuntimeError("falta el ícono")
        DialogoAcceso(con).deleteLater()
        ventana = VentanaPrincipal(con, vigilar_inactividad=False)
        ventana.show()
        for n in range(ventana.pestanas.count()):
            ventana.ir_a_modulo(n)
            app.processEvents()
        minimo = ventana.minimumSizeHint()
        ventana.hide()
        ventana.deleteLater()
        # El modo sin pantalla de Qt no trae fuentes en Windows y sus medidas no sirven.
        hay_fuentes = bool(QFontDatabase.families())
        if hay_fuentes and (minimo.width() > ANCHO_UTIL or minimo.height() > ALTO_UTIL):
            raise RuntimeError(f"la ventana pide {minimo.width()} × {minimo.height()} y no cabe en 1366 × 768")
        return (f"{ventana.pestanas.count()} módulos, Qt «{app.platformName()}», "
                + (f"mínimo {minimo.width()} × {minimo.height()}" if hay_fuentes else "sin fuentes"))

    def word():
        ruta = carpeta / "informe.docx"
        informe_financiero.generar(con, hoy.year, hoy.month, ruta)
        return f"{ruta.stat().st_size // 1024} KB"

    def excel():
        ruta = exportar_excel.exportar_cortes(con, hoy.year, [hoy.month], carpeta / "cortes.xlsx")
        archivo = proceso.analizar(con, ruta)
        if archivo.problema or archivo.validos != 1:
            raise RuntimeError(archivo.problema or f"se leyeron {archivo.validos} cortes")

    def respaldo():
        ruta = respaldos.crear(con, carpeta / "Respaldos", contrasena="clave de prueba")
        respaldos.restaurar(con, ruta, "clave de prueba")

    lineas, bien = [f"Control Interno {__version__}"], True
    for nombre, paso in (("Base de datos", base), ("Captura de un corte", captura),
                         ("Ventanas", ventanas), ("Informe Word con gráficas", word),
                         ("Excel: exportar y leer", excel), ("Respaldo cifrado y restauración", respaldo)):
        inicio = time.perf_counter()
        try:
            detalle = paso()
            lineas.append(f"[bien]  {nombre} ({time.perf_counter() - inicio:.2f} s)"
                          + (f": {detalle}" if detalle else ""))
        except Exception:  # noqa: BLE001 - se anota y se sigue con los demás pasos
            bien = False
            lineas.append(f"[FALLA] {nombre}\n{traceback.format_exc()}")
    con.close()
    return lineas, bien
