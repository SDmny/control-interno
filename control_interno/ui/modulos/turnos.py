"""RF-06: turnos por sucursal. Se puede dar de alta un turno en todas las sucursales a la vez."""
from PySide6.QtWidgets import QFormLayout, QHBoxLayout, QLineEdit

from control_interno.repos import sucursales, turnos
from control_interno.ui.widgets.combo_sucursal import ComboSucursal

from .catalogo import Fila, PantallaCatalogo

TODAS = "Todas las sucursales"


class PantallaTurnos(PantallaCatalogo):
    titulo = "Turnos"
    requisitos = "RF-06"
    descripcion = "Turnos de cada sucursal. La lista sigue a la sucursal elegida en la barra lateral."
    columnas = ["Turno", "Sucursal", "Cortes", "Estado"]
    singular = "turno"
    buscar_texto = "Buscar turno…"

    def extra_lista(self, barra: QHBoxLayout) -> None:
        self.cmb_filtro = ComboSucursal(self.con, TODAS)
        self.cmb_filtro.currentIndexChanged.connect(lambda _: self._filtro_cambiado())
        barra.addWidget(self.cmb_filtro)

    def _filtro_cambiado(self) -> None:
        self.recargar()
        if self.id_actual is None:
            self.cmb_sucursal.elegir(self.cmb_filtro.id_sucursal())

    def al_cambiar_contexto(self) -> None:
        self.cmb_filtro.elegir(self.contexto)

    def filas(self, texto, incluir_inactivos):
        texto = texto.strip().lower()
        return [
            Fila(t["id_turno"],
                 [t["nombre_turno"], t["sucursal"], t["cortes"],
                  "Activo" if t["activo"] else "Inactivo"],
                 bool(t["activo"]))
            for t in turnos.listar(self.con, self.cmb_filtro.id_sucursal(),
                                   solo_activos=not incluir_inactivos)
            if texto in t["nombre_turno"].lower()
        ]

    def crear_campos(self, form: QFormLayout) -> None:
        self.cmb_sucursal = ComboSucursal(self.con, TODAS)
        form.addRow("Sucursal *", self.cmb_sucursal)
        self.txt_nombre = QLineEdit()
        self.txt_nombre.setPlaceholderText("Ej. Matutino")
        form.addRow("Nombre del turno *", self.txt_nombre)

    def llenar_formulario(self, id_):
        t = turnos.obtener(self.con, id_) if id_ is not None else None
        self.txt_nombre.setText(t["nombre_turno"] if t else "")
        # Un turno ya creado pertenece a su sucursal; solo se renombra.
        self.cmb_sucursal.setEnabled(t is None)
        self.cmb_sucursal.elegir(t["id_sucursal"] if t else self.cmb_filtro.id_sucursal())
        self.txt_nombre.setFocus()

    def guardar_formulario(self, id_):
        if id_ is not None:
            turnos.renombrar(self.con, id_, self.txt_nombre.text())
            return id_
        id_suc = self.cmb_sucursal.id_sucursal()
        if id_suc is not None:
            return turnos.crear(self.con, id_suc, self.txt_nombre.text())
        ids = [s["id_sucursal"] for s in sucursales.listar(self.con)]
        if not ids:
            raise ValueError("Primero registre al menos una sucursal.")
        if turnos.crear_en_varias(self.con, ids, self.txt_nombre.text()) == 0:
            raise ValueError("Todas las sucursales ya tienen un turno con ese nombre.")
        return None

    def cambiar_estado(self, id_, activo):
        turnos.cambiar_estado(self.con, id_, activo)

    def eliminar(self, id_):
        turnos.eliminar(self.con, id_)

    def recargar(self) -> None:
        self.cmb_filtro.recargar()
        if hasattr(self, "cmb_sucursal"):
            self.cmb_sucursal.recargar()
        super().recargar()
