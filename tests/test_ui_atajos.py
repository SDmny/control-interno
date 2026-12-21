"""RF-36: pistas por niveles al soltar Alt, F1, Ctrl+1..7, Ctrl+Tab y el mapa único de atajos."""
import re
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractButton, QApplication

from control_interno.repos import empresa, sucursales
from control_interno.ui import atajos
from control_interno.ui.modulos import CATALOGOS, MODULOS
from control_interno.ui.modulos.registro_diario import RegistroDiario
from control_interno.ui.modulos.reportes import Reportes
from control_interno.ui.ventana_principal import VentanaPrincipal
from control_interno.ui.widgets.dialogo_atajos import DialogoAtajos
from control_interno.ui.widgets.pistas import (
    Pista,
    asignar_letras,
    candidatas,
    letra_subrayada,
)

DOC = Path(__file__).resolve().parent.parent / "docs" / "proceso-desarrollo.md"


@pytest.fixture
def ventana(qapp, con):
    empresa.guardar(con, "Farmacia del Centro")
    sucursales.crear(con, "CD", clave="100")
    sucursales.crear(con, "Suc 1", clave="1")
    v = VentanaPrincipal(con, vigilar_inactividad=False)
    v.show()
    v.activateWindow()
    QTest.qWaitForWindowActive(v)
    yield v
    v.pistas.ocultar()
    v.hide()
    v.deleteLater()


def _soltar_alt(v):
    destino = QApplication.focusWidget() or v
    QTest.keyPress(destino, Qt.Key_Alt)
    QTest.keyRelease(destino, Qt.Key_Alt)


def _teclear(v, texto):
    for c in texto:
        QTest.keyClick(QApplication.focusWidget() or v, c)


def _por_nombre(v, nombre) -> Pista:
    return next(p for p in v.pistas.nivel if p.nombre == nombre)


# --- letras -------------------------------------------------------------------------------
def test_letra_subrayada_y_candidatas():
    assert letra_subrayada("&Guardar") == "G"
    assert letra_subrayada("C&ierre de ejercicio") == "I"
    assert letra_subrayada("Tom && Jerry") == ""
    assert letra_subrayada("&Año") == "A"
    assert candidatas("Nuevo corte") == "NCUEVORT"


def test_letras_unicas_y_sin_prefijos():
    pistas = [Pista(nombre=f"b{i}", rect=None, accion=lambda: None, candidatas="AB")
              for i in range(40)]
    asignar_letras(pistas, reservadas={"E"})
    letras = [p.letras for p in pistas]
    assert len(set(letras)) == 40 and "E" not in letras
    # Ninguna pista es el inicio de otra: siempre se puede teclear completa.
    for a in letras:
        assert not any(b != a and b.startswith(a) for b in letras)


def test_subrayada_gana_y_no_se_repite():
    a = Pista("Guardar", None, lambda: None, preferida="G", candidatas="GUARD")
    b = Pista("Generar", None, lambda: None, preferida="G", candidatas="GENRA")
    asignar_letras([a, b])
    assert a.letras == "G" and b.letras == "E"


# --- pistas en la ventana -----------------------------------------------------------------
def test_alt_muestra_y_oculta_pistas(ventana):
    v = ventana
    _soltar_alt(v)
    assert v.pistas.activas
    letras = {p.nombre: p.letras for p in v.pistas.nivel}
    assert letras["Empresa"] == "E" and letras["Catálogos"] == "C" and letras["Ayuda"] == "U"
    assert letras["Registro diario"] == "1" and letras["Importar y exportar"] == "7"
    assert letras["Barra lateral"] == "L"
    assert v.pistas.capa.etiquetas()  # se dibujan
    _soltar_alt(v)  # Alt otra vez las oculta
    assert not v.pistas.activas


def test_alt_con_otra_tecla_no_muestra_pistas(ventana):
    v = ventana
    destino = QApplication.focusWidget() or v
    QTest.keyPress(destino, Qt.Key_Alt)
    QTest.keyClick(destino, Qt.Key_Left, Qt.AltModifier)  # Alt+← es un atajo, no pistas
    QTest.keyRelease(destino, Qt.Key_Alt)
    assert not v.pistas.activas


def test_numero_abre_modulo_y_muestra_su_nivel(ventana):
    v = ventana
    v.alternar_contexto()  # una sucursal, para que Registro diario muestre su formulario
    v.ir_a_modulo(1)
    _soltar_alt(v)
    _teclear(v, "1")
    assert isinstance(v.pestanas.currentWidget(), RegistroDiario)
    assert v.pistas.activas
    nombres = [p.nombre for p in v.pistas.nivel]
    assert "Nuevo corte" in nombres and "Guardar" in nombres
    # Esc regresa al primer nivel; Esc otra vez las oculta.
    QTest.keyClick(QApplication.focusWidget(), Qt.Key_Escape)
    assert v.pistas.activas and any(p.nombre == "Empresa" for p in v.pistas.nivel)
    QTest.keyClick(QApplication.focusWidget(), Qt.Key_Escape)
    assert not v.pistas.activas


def test_letra_de_boton_lo_pulsa(ventana):
    v = ventana
    v.alternar_contexto()
    registro = v.ir_a_modulo(0)
    v.pistas.mostrar()
    v.pistas.teclear("1")
    pulsado = []
    registro.btn_nuevo.clicked.connect(lambda: pulsado.append(True))
    _teclear(v, _por_nombre(v, "Nuevo corte").letras)
    assert pulsado and not v.pistas.activas


def test_mientras_hay_pistas_no_corren_atajos(ventana):
    v = ventana
    registro = v.ir_a_modulo(0)
    v.pistas.mostrar()
    vista_antes = registro.vista_tabla
    QTest.keyClick(QApplication.focusWidget(), Qt.Key_T, Qt.ControlModifier)  # Ctrl+T
    assert registro.vista_tabla == vista_antes and v.pistas.activas


def test_pestanas_internas_rearman_el_nivel(ventana):
    v = ventana
    v.alternar_contexto()
    reportes = v.ir_a_modulo(5)
    assert isinstance(reportes, Reportes)
    v.pistas.mostrar()
    v.pistas.teclear("6")
    barra = reportes.pestanas.tabBar()
    destino = barra.tabText(1).replace("&", "")
    v.pistas.teclear(_por_nombre(v, destino).letras)
    assert reportes.pestanas.currentIndex() == 1
    assert v.pistas.activas  # sigue en el nivel de la pantalla
    v.pistas.atras()  # y Esc regresa al primer nivel, no a la otra pestaña
    assert any(p.nombre == "Empresa" for p in v.pistas.nivel)


def test_deshabilitado_explica_y_no_actua(ventana):
    v = ventana
    v.alternar_contexto()
    v.ir_a_modulo(6)  # Importar y exportar: "Importar" sin archivos está deshabilitado
    v.pistas.mostrar()
    v.pistas.teclear("7")
    p = _por_nombre(v, "Importar")
    assert not p.habilitada
    v.pistas.teclear(p.letras)
    assert v.pistas.activas
    assert "no está disponible" in v.statusBar().currentMessage()


def test_letra_de_menu_lo_abre(ventana):
    v = ventana
    v.pistas.mostrar()
    v.pistas.teclear("E")
    assert not v.pistas.activas
    assert v.menuBar().activeAction().text() == "&Empresa"
    v.menuBar().activeAction().menu().close()


def test_pantalla_del_menu_tiene_volver_y_sus_botones(ventana):
    v = ventana
    v.abrir_desde_menu("Sucursales")
    v.pistas.mostrar()
    letras = {p.nombre: p.letras for p in v.pistas.nivel}
    assert letras["Volver a los módulos"] == "V" and letras["Empresa"] == "E"
    assert any(n.startswith("Guardar") for n in letras)
    v.pistas.teclear("V")
    assert v.paginas.currentIndex() == 0


def test_letra_inexistente_no_hace_nada(ventana):
    v = ventana
    v.pistas.mostrar()
    antes = list(v.pistas.nivel)
    assert not v.pistas.teclear("9")
    assert v.pistas.activas and v.pistas.nivel == antes


def test_clic_oculta_pistas(ventana):
    v = ventana
    v.pistas.mostrar()
    QTest.mouseClick(v.barra_lateral.viewport(), Qt.LeftButton)
    assert not v.pistas.activas


# --- atajos de la ventana -----------------------------------------------------------------
def test_ctrl_numero_va_al_modulo(ventana):
    v = ventana
    v.abrir_desde_menu("Turnos")
    QTest.keyClick(QApplication.focusWidget() or v, Qt.Key_3, Qt.ControlModifier)
    assert v.paginas.currentIndex() == 0 and v.pestanas.currentIndex() == 2
    assert v.pestanas.currentWidget().isAncestorOf(QApplication.focusWidget())
    QTest.keyClick(QApplication.focusWidget(), Qt.Key_7, Qt.ControlModifier)
    assert v.pestanas.currentIndex() == 6
    assert v.ir_a_modulo(9) is None  # no hay módulo 10


def test_ctrl_tab_alterna_empresa_y_sucursal(ventana):
    v = ventana
    assert v._contexto is None
    QTest.keyClick(QApplication.focusWidget() or v, Qt.Key_Tab, Qt.ControlModifier)
    assert v.lbl_sucursal.text() == "Sucursal: CD"
    v.siguiente_sucursal()
    assert v.lbl_sucursal.text() == "Sucursal: Suc 1"
    QTest.keyClick(QApplication.focusWidget() or v, Qt.Key_Tab, Qt.ControlModifier)
    assert v.lbl_sucursal.text() == "Vista general"
    # Regresa a la última sucursal elegida, no a la primera.
    QTest.keyClick(QApplication.focusWidget() or v, Qt.Key_Tab, Qt.ControlModifier)
    assert v.lbl_sucursal.text() == "Sucursal: Suc 1"
    v.siguiente_sucursal()  # después de la última, la primera
    assert v.lbl_sucursal.text() == "Sucursal: CD"


def test_ctrl_tab_sin_sucursales_avisa(qapp, con):
    v = VentanaPrincipal(con, vigilar_inactividad=False)
    v.alternar_contexto()
    assert v._contexto is None and "No hay sucursales" in v.statusBar().currentMessage()


def test_menus_con_letra_en_cada_opcion(ventana):
    v = ventana
    assert v.acciones["Datos de la empresa"].text() == "&Datos de la empresa"
    assert v.acciones["Atajos de teclado"].shortcut() == QKeySequence("F1")
    assert v.acciones["Sucursales"].shortcut().isEmpty()  # Ctrl+1 ahora es Registro diario
    for accion in v.menuBar().actions():
        letras = [letra_subrayada(a.text()) for a in accion.menu().actions() if not a.isSeparator()]
        assert all(letras) and len(set(letras)) == len(letras), accion.text()


def test_f1_muestra_atajos_de_la_pantalla_primero(qapp):
    d = DialogoAtajos("Faltantes de caja")
    assert d.lista[0].aplica_a("Faltantes de caja")
    assert len(d.lista) == len(atajos.ATAJOS)
    d.txt_buscar.setText("sucursal")
    assert {"Ctrl+Tab", "Ctrl+Shift+Tab"} <= {a.tecla for a in d.visibles()}
    assert all("sucursal" in " ".join(a).lower() for a in d.visibles())
    d.show()
    QTest.qWaitForWindowActive(d)
    QTest.keyClick(d.txt_buscar, Qt.Key_Down)
    assert d.tabla.hasFocus()
    d.close()


def test_f1_abre_desde_la_ventana(ventana, monkeypatch):
    v = ventana
    abiertos = []
    monkeypatch.setattr(DialogoAtajos, "exec", lambda self: abiertos.append(self) or 0)
    v.ir_a_modulo(3)
    QTest.keyClick(QApplication.focusWidget(), Qt.Key_F1)
    assert abiertos and abiertos[0].lista[0].aplica_a("Faltantes de caja")


# --- mapa único y sin choques -------------------------------------------------------------
def test_tabla_del_documento_sale_del_mapa():
    texto = DOC.read_text(encoding="utf-8")
    bloque = re.search(r"<!-- atajos:inicio -->\n(.*?)\n\s*<!-- atajos:fin -->", texto, re.DOTALL)
    assert bloque, "falta la tabla de atajos en docs/proceso-desarrollo.md"
    en_doc = "\n".join(l.strip() for l in bloque.group(1).splitlines())
    assert en_doc == atajos.tabla_markdown(), "corra: python -m control_interno.ui.atajos"


def test_pantallas_del_mapa_existen():
    titulos = {c.titulo for c in MODULOS} | {c.titulo for c in CATALOGOS.values()}
    titulos |= {atajos.GENERAL, atajos.CAPTURA, "Acceso", "Asistente de primer uso",
                "Clave de recuperación"}
    for a in atajos.ATAJOS:
        for donde in a.donde.split(","):
            assert donde.strip() in titulos, (a.tecla, donde)


def test_atajos_de_ventana_no_chocan_con_pantallas(ventana):
    v = ventana
    globales = {QKeySequence(f"Ctrl+{i}") for i in range(1, 8)}
    globales |= {QKeySequence("Ctrl+Tab"), QKeySequence("Ctrl+Shift+Tab"), QKeySequence("F1")}
    globales |= {a.shortcut() for a in v.acciones.values() if not a.shortcut().isEmpty()}
    for opcion in CATALOGOS:
        v.abrir(opcion)
    for pantalla in v.pantallas:
        propias = [s.key() for s in pantalla.findChildren(QShortcut)]
        propias += [b.shortcut() for b in pantalla.findChildren(QAbstractButton)
                    if not b.shortcut().isEmpty()]
        choques = [k.toString() for k in propias if k in globales]
        assert not choques, (pantalla.titulo, choques)
