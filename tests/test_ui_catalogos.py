"""Pantallas del bloque A (RF-04 a RF-08) manejadas como lo haría el contador."""
import pytest
from PySide6.QtCore import Qt

from control_interno.repos import cajeros, empresa, sucursales, turnos
from control_interno.ui.ventana_principal import VentanaPrincipal


@pytest.fixture
def ventana(qapp, con):
    empresa.guardar(con, "Farmacia")
    v = VentanaPrincipal(con)
    yield v
    v.close()


def _opciones_laterales(v):
    lista = v.barra_lateral
    return [lista.item(i).text() for i in range(lista.count())
            if lista.item(i).flags() & Qt.ItemIsSelectable]


def test_menu_abre_las_pantallas_de_catalogo(ventana):
    for opcion, titulo in [("Datos de la empresa", "Datos de la empresa"),
                           ("Sucursales", "Sucursales"), ("Turnos", "Turnos"),
                           ("Cajeros", "Cajeros")]:
        ventana.acciones[opcion].trigger()
        assert ventana.pantalla_visible().titulo == titulo
    # abrir otra vez no crea otra pantalla
    antes = len(ventana.pantallas)
    ventana.acciones["Turnos"].trigger()
    assert len(ventana.pantallas) == antes
    ventana.volver()
    assert ventana.paginas.currentIndex() == 0


def test_alta_de_sucursal_actualiza_barra_lateral(ventana, con):
    p = ventana.abrir("Sucursales")
    p.txt_nombre.setText("CD")
    p.txt_clave.setText("100")
    p.btn_guardar.click()
    assert not p.lbl_error.isVisibleTo(p)
    assert "CD" in _opciones_laterales(ventana)
    s = sucursales.listar(con)[0]
    assert s["clave"] == "100"
    # se crean los turnos sugeridos
    assert [t["nombre_turno"] for t in turnos.listar(con, s["id_sucursal"])] == ["Matutino", "Vespertino"]
    assert p.tabla.rowCount() == 1


def test_sucursal_duplicada_muestra_error(ventana, con):
    sucursales.crear(con, "Suc 1")
    p = ventana.abrir("Sucursales")
    p.txt_nombre.setText("suc 1")
    p.btn_guardar.click()
    assert p.lbl_error.isVisibleTo(p)
    assert "Ya existe" in p.lbl_error.text()


def test_desactivar_sucursal_la_quita_de_la_barra(ventana, con):
    s = sucursales.crear(con, "Suc 3")
    ventana.refrescar()
    p = ventana.abrir("Sucursales")
    assert p.seleccionar(s)
    p.editar(s)
    p.btn_estado.click()
    assert "Suc 3" not in _opciones_laterales(ventana)
    assert p.tabla.rowCount() == 0          # sin "Mostrar inactivos"
    p.chk_inactivos.setChecked(True)
    assert p.tabla.rowCount() == 1


def test_eliminar_sucursal_con_cortes_avisa(ventana, con):
    s = sucursales.crear(con, "A")
    t = turnos.crear(con, s, "Matutino")
    con.execute("INSERT INTO registro_diario (id_sucursal, id_turno, fecha) VALUES (?, ?, '2026-08-01')",
                (s, t))
    p = ventana.abrir("Sucursales")
    p.confirmar = lambda _pregunta: True
    p.editar(s)
    p.btn_eliminar.click()
    assert "Inactiva" in p.lbl_error.text()
    assert sucursales.obtener(con, s) is not None


def test_turno_en_todas_las_sucursales_y_filtro_por_contexto(ventana, con):
    a, b = sucursales.crear(con, "A"), sucursales.crear(con, "B")
    ventana.refrescar()
    p = ventana.abrir("Turnos")
    p.cmb_sucursal.elegir(None)  # "Todas las sucursales"
    p.txt_nombre.setText("Matutino")
    p.btn_guardar.click()
    assert p.tabla.rowCount() == 2
    # elegir la sucursal B en la barra lateral filtra la lista
    for i in range(ventana.barra_lateral.count()):
        if ventana.barra_lateral.item(i).text() == "B":
            ventana.barra_lateral.setCurrentRow(i)
    assert p.cmb_filtro.id_sucursal() == b
    assert p.tabla.rowCount() == 1
    # nuevo turno se propone en la sucursal filtrada
    p.nuevo()
    assert p.cmb_sucursal.id_sucursal() == b
    p.txt_nombre.setText("matutino")
    p.btn_guardar.click()
    assert "Ya existe un turno" in p.lbl_error.text()
    assert len(turnos.listar(con, a)) == 1


def test_cajero_alta_busqueda_y_edicion(ventana, con):
    s = sucursales.crear(con, "Suc 2")
    cajeros.crear(con, "Juan Pérez")
    ventana.refrescar()
    p = ventana.abrir("Cajeros")
    p.txt_nombre.setText("Ana López")
    p.cmb_sucursal.elegir(s)
    p.btn_guardar.click()
    assert p.tabla.rowCount() == 2
    p.txt_buscar.setText("lóp")
    assert p.tabla.rowCount() == 1
    assert p.tabla.item(0, 1).text() == "Suc 2"
    id_ana = p.ids_en_lista()[0]
    p.editar(id_ana)
    p.txt_nombre.setText("Ana López Ruiz")
    p.cmb_sucursal.elegir(None)
    p.btn_guardar.click()
    c = cajeros.obtener(con, id_ana)
    assert (c["nombre"], c["id_sucursal_preferida"]) == ("Ana López Ruiz", None)


def test_empresa_valida_y_guarda(ventana, con):
    p = ventana.abrir("Datos de la empresa")
    f = p.formulario
    f.txt_nombre.setText("")
    f.btn_guardar.click()
    assert "nombre de empresa" in f.lbl_error.text()
    f.txt_nombre.setText("Farmacia Nueva")
    f.txt_rfc.setText("abc123")
    f.btn_guardar.click()
    assert "RFC" in f.lbl_error.text()
    f.txt_rfc.setText("abc123456xy9")
    f.btn_guardar.click()
    assert not f.lbl_error.isVisibleTo(f)
    assert empresa.obtener(con)["rfc"] == "ABC123456XY9"
    assert ventana.lbl_nombre_empresa.text() == "Farmacia Nueva"


def test_logo_se_reduce_y_guarda(ventana, con, tmp_path):
    from PySide6.QtGui import QImage

    from control_interno.ui.modulos.empresa import LADO_MAX_LOGO, imagen_a_png

    ruta = tmp_path / "logo.png"
    img = QImage(1200, 300, QImage.Format_RGB32)
    img.fill(0x6B2A5F)
    img.save(str(ruta))
    datos = imagen_a_png(str(ruta))
    leida = QImage.fromData(datos)
    assert max(leida.width(), leida.height()) == LADO_MAX_LOGO
    with pytest.raises(ValueError):
        imagen_a_png(str(tmp_path / "no-existe.png"))
    f = ventana.abrir("Datos de la empresa").formulario
    f.poner_logo(datos)
    f.btn_guardar.click()
    assert empresa.obtener(con)["logotipo"] == datos


def test_modulos_reciben_contexto(ventana, con):
    sucursales.crear(con, "A")
    ventana.refrescar()
    registro = ventana.pestanas.widget(0)
    assert "Seleccione una sucursal" in registro.nota.text()
    for i in range(ventana.barra_lateral.count()):
        if ventana.barra_lateral.item(i).text() == "A":
            ventana.barra_lateral.setCurrentRow(i)
    assert registro.contexto is not None
    assert registro.contenido.isVisibleTo(registro)       # ya muestra la captura
    concentrado = ventana.pestanas.widget(5)               # un módulo aún sin construir (Reportes)
    assert concentrado.contexto == registro.contexto
    assert "Pendiente" in concentrado.nota.text()
    assert ventana.pestanas.widget(1).contexto == registro.contexto  # Corte del mes
