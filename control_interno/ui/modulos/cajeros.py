"""RF-07: catálogo de cajeros. Sin turno fijo; la sucursal es solo preferencia.

En la captura del corte se eligen con ui/widgets/selector_cajero.py (autocompletado).
"""
from PySide6.QtCore import QStringListModel, Qt
from PySide6.QtWidgets import QCompleter, QFormLayout, QLineEdit

from control_interno.repos import cajeros
from control_interno.ui.widgets.combo_sucursal import ComboSucursal

from .catalogo import Fila, PantallaCatalogo


class PantallaCajeros(PantallaCatalogo):
    titulo = "Cajeros"
    requisitos = "RF-07"
    descripcion = ("Responsables de los cortes. La sucursal preferida solo sirve para "
                   "mostrarlos primero al capturar.")
    columnas = ["Nombre", "Sucursal preferida", "Cortes", "Estado"]
    singular = "cajero"
    buscar_texto = "Buscar por nombre…"

    def filas(self, texto, incluir_inactivos):
        lista = cajeros.listar(self.con, texto, solo_activos=not incluir_inactivos)
        if hasattr(self, "_nombres"):
            self._nombres.setStringList([c["nombre"] for c in lista])
        return [
            Fila(c["id_cajero"],
                 [c["nombre"], c["sucursal"] or "Sin preferencia", c["cortes"],
                  "Activo" if c["activo"] else "Inactivo"],
                 bool(c["activo"]))
            for c in lista
        ]

    def construir(self) -> None:
        super().construir()
        # Autocompletado en la búsqueda: coincide en cualquier parte del nombre.
        self._nombres = QStringListModel(self)
        completador = QCompleter(self._nombres, self)
        completador.setCaseSensitivity(Qt.CaseInsensitive)
        completador.setFilterMode(Qt.MatchContains)
        self.txt_buscar.setCompleter(completador)
        self.recargar()

    def crear_campos(self, form: QFormLayout) -> None:
        self.txt_nombre = QLineEdit()
        self.txt_nombre.setPlaceholderText("Nombre y apellido")
        form.addRow("Nombre *", self.txt_nombre)
        self.cmb_sucursal = ComboSucursal(self.con, "Sin preferencia")
        form.addRow("Sucursal preferida", self.cmb_sucursal)

    def llenar_formulario(self, id_):
        c = cajeros.obtener(self.con, id_) if id_ is not None else None
        self.txt_nombre.setText(c["nombre"] if c else "")
        self.cmb_sucursal.elegir(c["id_sucursal_preferida"] if c else self.contexto)
        self.txt_nombre.setFocus()

    def guardar_formulario(self, id_):
        if id_ is None:
            return cajeros.crear(self.con, self.txt_nombre.text(), self.cmb_sucursal.id_sucursal())
        cajeros.actualizar(self.con, id_, self.txt_nombre.text(), self.cmb_sucursal.id_sucursal())
        return id_

    def cambiar_estado(self, id_, activo):
        cajeros.cambiar_estado(self.con, id_, activo)

    def eliminar(self, id_):
        cajeros.eliminar(self.con, id_)

    def recargar(self) -> None:
        if hasattr(self, "cmb_sucursal"):
            self.cmb_sucursal.recargar()
        super().recargar()
