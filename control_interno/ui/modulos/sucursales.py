"""RF-05: alta, edición y baja de sucursales. CD es una sucursal más."""
from PySide6.QtWidgets import QFormLayout, QLabel, QLineEdit

from control_interno.repos import sucursales, turnos

from .catalogo import Fila, PantallaCatalogo

TURNOS_SUGERIDOS = "Matutino, Vespertino"


class PantallaSucursales(PantallaCatalogo):
    titulo = "Sucursales"
    requisitos = "RF-05"
    descripcion = "Sucursales de la empresa. Las inactivas no salen en la barra lateral ni en la captura."
    columnas = ["Nombre", "Clave", "Turnos", "Cortes", "Estado"]
    singular = "sucursal"
    femenino = True
    buscar_texto = "Buscar sucursal…"

    def filas(self, texto, incluir_inactivos):
        texto = texto.strip().lower()
        return [
            Fila(s["id_sucursal"],
                 [s["nombre"], s["clave"], s["turnos"] or "Sin turnos", s["cortes"],
                  "Activa" if s["activa"] else "Inactiva"],
                 bool(s["activa"]))
            for s in sucursales.listar_con_resumen(self.con, solo_activas=not incluir_inactivos)
            if texto in s["nombre"].lower() or texto in (s["clave"] or "").lower()
        ]

    def crear_campos(self, form: QFormLayout) -> None:
        self.txt_nombre = QLineEdit()
        self.txt_nombre.setPlaceholderText("Ej. Suc 1 o CD")
        form.addRow("Nombre *", self.txt_nombre)
        self.txt_clave = QLineEdit()
        self.txt_clave.setPlaceholderText("Clave del Excel, ej. 100")
        form.addRow("Clave", self.txt_clave)
        self.txt_direccion = QLineEdit()
        form.addRow("Dirección", self.txt_direccion)
        self.lbl_turnos = QLabel("Turnos iniciales (separados por coma)")
        self.txt_turnos = QLineEdit()
        form.addRow(self.lbl_turnos, self.txt_turnos)

    def llenar_formulario(self, id_):
        s = sucursales.obtener(self.con, id_) if id_ is not None else None
        self.txt_nombre.setText(s["nombre"] if s else "")
        self.txt_clave.setText((s["clave"] or "") if s else "")
        self.txt_direccion.setText((s["direccion"] or "") if s else "")
        # Los turnos de una sucursal existente se manejan en Catálogos > Turnos.
        self.txt_turnos.setText(TURNOS_SUGERIDOS)
        self.lbl_turnos.setVisible(s is None)
        self.txt_turnos.setVisible(s is None)
        self.txt_nombre.setFocus()

    def guardar_formulario(self, id_):
        nombre, clave = self.txt_nombre.text(), self.txt_clave.text()
        direccion = self.txt_direccion.text()
        if id_ is not None:
            sucursales.actualizar(self.con, id_, nombre, direccion, clave)
            return id_
        id_ = sucursales.crear(self.con, nombre, direccion, clave)
        for nombre_turno in self.txt_turnos.text().split(","):
            if nombre_turno.strip():
                turnos.crear_en_varias(self.con, [id_], nombre_turno)
        return id_

    def cambiar_estado(self, id_, activo):
        sucursales.cambiar_estado(self.con, id_, activo)

    def eliminar(self, id_):
        sucursales.eliminar(self.con, id_)
