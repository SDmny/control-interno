"""Pantalla Importar y exportar (RF-32, RF-33) manejada como lo haría el contador."""
from datetime import datetime

import openpyxl
import pytest

from control_interno.importacion import excel_cortes, proceso
from control_interno.repos import empresa, sucursales, turnos
from control_interno.ui.modulos.migracion import Migracion
from control_interno.ui.ventana_principal import VentanaPrincipal


def _libro(tmp_path, filas, encabezados=None, nombre="cortes.xlsx"):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "08"
    for col, valor in enumerate(encabezados or ["Agosto 2026.", "Suc 2 Matutino", "Efectivo Retirado"],
                                start=1):
        ws.cell(3, col, valor)
    for fila in filas:
        ws.append(fila)
    ws.append(["Total"])
    ruta = tmp_path / nombre
    wb.save(ruta)
    return ruta


@pytest.fixture
def ventana(qapp, con):
    empresa.guardar(con, "Farmacia")
    v = VentanaPrincipal(con)
    yield v
    v.close()


@pytest.fixture
def pantalla(ventana):
    return next(p for p in ventana.pantallas if isinstance(p, Migracion))


def test_vista_previa_e_importar_actualiza_barra_lateral(ventana, pantalla, con, tmp_path):
    ruta = _libro(tmp_path, [[datetime(2026, 8, 1), 1000, 1000],
                             [datetime(2026, 8, 2), 1000, -1]])
    pantalla.agregar([ruta])
    assert pantalla.lista.count() == 1
    assert "1 válidas · 1 con error" in pantalla.lista.item(0).text()
    assert pantalla.tabla_errores.rowCount() == 1
    assert pantalla.tabla_errores.item(0, 4).text() == "El efectivo no puede ser negativo."
    assert pantalla.btn_importar.isEnabled() and pantalla.btn_errores.isEnabled()

    resumen = pantalla.importar()
    assert (resumen.nuevos, resumen.con_error) == (1, 1)
    assert "Cortes nuevos: 1" in pantalla.lbl_resultado.text()
    lateral = [ventana.barra_lateral.item(i).text() for i in range(ventana.barra_lateral.count())]
    assert "Suc 2" in lateral  # la sucursal creada en la migración ya aparece
    # el archivo se queda en la lista por sus errores, y ahora su corte ya existe
    assert pantalla.archivos[0].existentes == 1
    assert pantalla.exportar_errores(tmp_path / "e.xlsx").exists()


def test_reemplazar_pide_confirmacion(pantalla, con, tmp_path):
    ruta = _libro(tmp_path, [[datetime(2026, 8, 1), 1000, 1000]])
    pantalla.agregar([ruta])
    pantalla.importar()
    pantalla.archivos = []
    pantalla.agregar([_libro(tmp_path, [[datetime(2026, 8, 1), 2000, 2000]], nombre="b.xlsx")])
    pantalla.rb_reemplazar.setChecked(True)
    preguntas = []
    pantalla.confirmar = lambda texto: preguntas.append(texto) or False
    assert pantalla.importar() is None
    assert "se reemplazarán con los del archivo: 1" in preguntas[0]
    pantalla.confirmar = lambda texto: True
    assert pantalla.importar().reemplazados == 1
    assert con.execute("SELECT total_ventas FROM registro_diario").fetchone()[0] == 200000


def test_archivo_rechazado_no_se_puede_importar(pantalla, tmp_path):
    ruta = tmp_path / "x.xlsx"
    ruta.write_text("no soy excel")
    pantalla.agregar([ruta])
    assert "rechazado" in pantalla.lista.item(0).text()
    assert pantalla.lbl_problema.isVisibleTo(pantalla)
    assert not pantalla.btn_importar.isEnabled()


def test_mapeo_desde_la_pantalla(pantalla, tmp_path):
    ruta = _libro(tmp_path, [[datetime(2026, 8, 1), 1000, 1000]],
                  encabezados=["Agosto 2026.", "Suc 2 Matutino", "Efvo. en caja"])
    pantalla.agregar([ruta])
    assert pantalla.tabla_mapeo.rowCount() == 1
    assert pantalla.btn_mapeo.isVisibleTo(pantalla)
    combo = pantalla.tabla_mapeo.cellWidget(0, 1)
    combo.setCurrentIndex(combo.findData("efectivo"))
    pantalla.btn_mapeo.click()
    assert pantalla.tabla_mapeo.rowCount() == 0
    assert pantalla.archivos[0].cortes.cortes[0].efectivo == 100000


def test_exportar_y_plantilla(pantalla, con, tmp_path):
    s = sucursales.crear(con, "Suc 1")
    turnos.crear(con, s, "Matutino")
    pantalla.spn_anio.setValue(2026)
    pantalla.cmb_desde.setCurrentIndex(7)
    pantalla.cmb_hasta.setCurrentIndex(8)
    salida = pantalla.exportar(tmp_path / "c.xlsx")
    assert openpyxl.load_workbook(salida).sheetnames == ["08", "09", "Instrucciones"]

    pantalla.cmb_hasta.setCurrentIndex(6)  # julio < agosto
    assert pantalla.exportar(tmp_path / "d.xlsx") is None
    assert pantalla.lbl_error_exportar.isVisibleTo(pantalla)

    plantilla = pantalla.descargar_plantilla(tmp_path / "p.xlsx")
    assert excel_cortes.leer(plantilla).es_plantilla


def test_catalogos_plantilla_e_importacion(ventana, pantalla, con, tmp_path):
    pantalla.cmb_tabla.setCurrentIndex(1)  # Catálogos
    assert pantalla.exporta_catalogos()
    assert not pantalla.spn_anio.isEnabled() and not pantalla.cmb_desde.isEnabled()

    plantilla = pantalla.descargar_plantilla(tmp_path / "cat.xlsx")
    libro = openpyxl.load_workbook(plantilla)
    libro["Sucursales"].append(["5", "Suc 5", None, None])
    libro["Turnos"].append(["Suc 5", "Matutino", None])
    libro["Cajeros"].append(["Rosa", "Suc 5", None])
    libro.save(plantilla)

    pantalla.agregar([plantilla])
    assert "Plantilla de catálogos · 3 válidas" in pantalla.lista.item(0).text()
    assert "Sucursales: altas: 1, con cambios: 0, sin cambios: 0." in pantalla.lbl_detalle.text()
    resumen = pantalla.importar()
    assert resumen.catalogos["Cajeros"].nuevos == 1
    assert "Turnos: altas: 1" in pantalla.lbl_resultado.text()
    lateral = [ventana.barra_lateral.item(i).text() for i in range(ventana.barra_lateral.count())]
    assert "Suc 5" in lateral
    assert pantalla.lista.count() == 0  # sin errores, sale de la lista

    exportado = pantalla.exportar(tmp_path / "todo.xlsx")
    assert openpyxl.load_workbook(exportado)["Cajeros"]["A2"].value == "Rosa"

    pantalla.cmb_tabla.setCurrentIndex(0)
    assert pantalla.spn_anio.isEnabled()


def test_catalogos_con_error_se_muestran_y_no_se_importan(pantalla, con, tmp_path):
    pantalla.cmb_tabla.setCurrentIndex(1)
    plantilla = pantalla.descargar_plantilla(tmp_path / "cat.xlsx")
    libro = openpyxl.load_workbook(plantilla)
    libro["Turnos"].append(["No existe", "Matutino", None])
    libro.save(plantilla)
    pantalla.agregar([plantilla])
    assert "rechazado" in pantalla.lista.item(0).text()
    assert pantalla.lbl_problema.isVisibleTo(pantalla)
    assert pantalla.tabla_errores.item(0, 0).text() == "Turnos"
    assert not pantalla.btn_importar.isEnabled()


def test_importar_informa_el_avance(con, tmp_path):
    """ERS 3.3.1: la migración muestra una barra de progreso con lo que lleva importado."""
    empresa.guardar(con, "Farmacia")
    rutas = [_libro(tmp_path, [[datetime(2026, 8, d), 1000, 1000] for d in range(1, 4)], nombre=n)
             for n in ("a.xlsx", "b.xlsx")]
    avances = []
    proceso.importar(con, [proceso.analizar(con, r) for r in rutas], True,
                     lambda hechos, total: avances.append((hechos, total)))
    assert avances == [(0, 6), (3, 6), (3, 6), (6, 6)]
