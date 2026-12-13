"""Pantalla de catálogo: lista a la izquierda, formulario a la derecha.

Sirve para sucursales, turnos y cajeros (y para cualquier lista que se edite igual).
La subclase solo dice qué columnas, qué filas y qué hacer al guardar/eliminar.
"""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
)

from control_interno.ui import tema
from control_interno.ui.widgets.divisor import Divisor

from .base import Pantalla, etiqueta_error, seccion


class Fila:
    """Un renglón de la tabla: id, textos de cada columna y si está activo."""

    def __init__(self, id_: int, valores: list, activo: bool = True):
        self.id = id_
        self.valores = ["" if v is None else str(v) for v in valores]
        self.activo = activo


_ACTIVO = Qt.UserRole + 1


class PantallaCatalogo(Pantalla):
    columnas: list[str] = []
    singular = "registro"   # "sucursal"
    femenino = False        # para decir "Nueva sucursal", "Sucursal guardada"
    buscar_texto = "Buscar…"

    # --- lo que define cada catálogo ---------------------------------------
    def filas(self, texto: str, incluir_inactivos: bool) -> list[Fila]:
        raise NotImplementedError

    def crear_campos(self, form: QFormLayout) -> None:
        raise NotImplementedError

    def llenar_formulario(self, id_: int | None) -> None:
        """None = formulario vacío para dar de alta."""
        raise NotImplementedError

    def guardar_formulario(self, id_: int | None) -> int:
        """Guarda y regresa el id. Lanza ValueError con el mensaje para el usuario."""
        raise NotImplementedError

    def cambiar_estado(self, id_: int, activo: bool) -> None:
        raise NotImplementedError

    def eliminar(self, id_: int) -> None:
        raise NotImplementedError

    @property
    def nuevo_texto(self) -> str:
        return "Nueva" if self.femenino else "Nuevo"

    def _participio(self, verbo: str) -> str:
        """'guardad' -> 'Sucursal guardada' / 'Cajero guardado'."""
        return f"{self.singular.capitalize()} {verbo}{'a' if self.femenino else 'o'}."

    def extra_lista(self, barra: QHBoxLayout) -> None:
        """Controles adicionales junto a la búsqueda (ej. filtro por sucursal)."""

    # --- construcción ---------------------------------------------------------
    def construir(self) -> None:
        self.id_actual: int | None = None
        fila = Divisor(self.con, f"catalogo_{self.singular}")  # lista | formulario, ajustable

        marco_lista, capa_lista = seccion()
        barra = QHBoxLayout()
        self.txt_buscar = QLineEdit()
        self.txt_buscar.setPlaceholderText(self.buscar_texto)
        self.txt_buscar.setClearButtonEnabled(True)
        self.txt_buscar.setMinimumWidth(170)
        self.txt_buscar.textChanged.connect(lambda _: self.recargar())
        barra.addWidget(self.txt_buscar, 1)
        self.extra_lista(barra)
        self.chk_inactivos = QCheckBox("Mostrar inactivos")
        self.chk_inactivos.toggled.connect(lambda _: self.recargar())
        barra.addWidget(self.chk_inactivos)
        self.btn_nuevo = QPushButton(f"{self.nuevo_texto} {self.singular}")
        self.btn_nuevo.clicked.connect(self.nuevo)
        barra.addWidget(self.btn_nuevo)
        capa_lista.addLayout(barra)

        self.tabla = QTableWidget(0, len(self.columnas))
        self.tabla.setHorizontalHeaderLabels(self.columnas)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabla.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabla.setShowGrid(False)
        self.tabla.setAlternatingRowColors(False)
        self.tabla.verticalHeader().hide()
        self.tabla.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.tabla.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tabla.itemSelectionChanged.connect(self._seleccion_cambiada)
        capa_lista.addWidget(self.tabla, 1)
        self.lbl_conteo = QLabel()
        self.lbl_conteo.setProperty("rol", "subtitulo")
        capa_lista.addWidget(self.lbl_conteo)
        fila.addWidget(marco_lista)

        marco_form, capa_form = seccion()
        marco_form.setMinimumWidth(320)
        self.lbl_form = QLabel()
        self.lbl_form.setProperty("rol", "titulo_seccion")
        capa_form.addWidget(self.lbl_form)
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignLeft)
        form.setRowWrapPolicy(QFormLayout.WrapAllRows)
        form.setVerticalSpacing(8)
        self.crear_campos(form)
        capa_form.addLayout(form)
        self.lbl_error = etiqueta_error()
        capa_form.addWidget(self.lbl_error)

        botones = QHBoxLayout()
        self.btn_guardar = QPushButton("Guardar")
        self.btn_guardar.setDefault(True)
        self.btn_guardar.clicked.connect(self.guardar)
        botones.addWidget(self.btn_guardar)
        self.btn_cancelar = QPushButton("Cancelar")
        self.btn_cancelar.setProperty("secundario", True)
        self.btn_cancelar.clicked.connect(self.nuevo)
        botones.addWidget(self.btn_cancelar)
        botones.addStretch()
        capa_form.addLayout(botones)

        acciones = QHBoxLayout()
        self.btn_estado = QPushButton()
        self.btn_estado.setProperty("secundario", True)
        self.btn_estado.clicked.connect(self._alternar_estado)
        acciones.addWidget(self.btn_estado)
        self.btn_eliminar = QPushButton("Eliminar")
        self.btn_eliminar.setProperty("peligro", True)
        self.btn_eliminar.clicked.connect(self._eliminar)
        acciones.addWidget(self.btn_eliminar)
        acciones.addStretch()
        capa_form.addLayout(acciones)
        capa_form.addStretch()
        fila.addWidget(marco_form)
        fila.setStretchFactor(0, 3)
        fila.setStretchFactor(1, 2)
        fila.recuperar()
        self.divisor = fila

        self.cuerpo.addWidget(fila, 1)
        # Teclado (docs/proceso-desarrollo.md): Ctrl+S guarda, Esc cancela, Ctrl+N nuevo.
        QShortcut(QKeySequence("Ctrl+S"), self, activated=self.guardar)
        QShortcut(QKeySequence("Ctrl+N"), self, activated=self.nuevo)
        esc = QShortcut(QKeySequence("Esc"), marco_form, activated=self.nuevo)
        esc.setContext(Qt.WidgetWithChildrenShortcut)
        self.btn_guardar.setToolTip("Guardar (Ctrl+S)")
        self.btn_cancelar.setToolTip("Cancelar (Esc)")
        self.btn_nuevo.setToolTip(f"{self.nuevo_texto} {self.singular} (Ctrl+N)")
        self.recargar()
        self.nuevo()

    # --- lista ---------------------------------------------------------------
    def recargar(self) -> None:
        filas = self.filas(self.txt_buscar.text(), self.chk_inactivos.isChecked())
        seleccion = self.id_actual
        apagado = QColor(tema.COLORES["texto_suave"])
        self.tabla.blockSignals(True)
        self.tabla.setRowCount(len(filas))
        for r, f in enumerate(filas):
            for c, valor in enumerate(f.valores):
                item = QTableWidgetItem(valor)
                item.setData(Qt.UserRole, f.id)
                item.setData(_ACTIVO, f.activo)
                if not f.activo:
                    item.setForeground(apagado)
                self.tabla.setItem(r, c, item)
        self.tabla.blockSignals(False)
        self.lbl_conteo.setText(f"{len(filas)} en la lista")
        if seleccion is not None and not self.seleccionar(seleccion):
            self.tabla.clearSelection()

    def seleccionar(self, id_: int) -> bool:
        for r in range(self.tabla.rowCount()):
            if self.tabla.item(r, 0).data(Qt.UserRole) == id_:
                self.tabla.blockSignals(True)
                self.tabla.selectRow(r)
                self.tabla.blockSignals(False)
                return True
        return False

    def ids_en_lista(self) -> list[int]:
        return [self.tabla.item(r, 0).data(Qt.UserRole) for r in range(self.tabla.rowCount())]

    def _seleccion_cambiada(self) -> None:
        filas = self.tabla.selectionModel().selectedRows()
        if filas:
            self.editar(self.tabla.item(filas[0].row(), 0).data(Qt.UserRole))

    # --- formulario ------------------------------------------------------------
    def nuevo(self) -> None:
        self.id_actual = None
        self.tabla.clearSelection()
        self.lbl_form.setText(f"{self.nuevo_texto} {self.singular}")
        self.llenar_formulario(None)
        self._mostrar_error("")
        self.btn_estado.hide()
        self.btn_eliminar.hide()

    def editar(self, id_: int) -> None:
        self.id_actual = id_
        self.lbl_form.setText(f"Editar {self.singular}")
        self.llenar_formulario(id_)
        self._mostrar_error("")
        activo = self.esta_activo(id_)
        self.btn_estado.setText("Desactivar" if activo else "Activar")
        self.btn_estado.show()
        self.btn_eliminar.show()

    def esta_activo(self, id_: int) -> bool:
        for r in range(self.tabla.rowCount()):
            if self.tabla.item(r, 0).data(Qt.UserRole) == id_:
                return bool(self.tabla.item(r, 0).data(_ACTIVO))
        return True

    def guardar(self) -> None:
        era_nuevo = self.id_actual is None
        try:
            id_ = self.guardar_formulario(self.id_actual)
        except ValueError as e:
            self._mostrar_error(str(e))
            return
        self.aviso.emit(self._participio("guardad"))
        self.recargar()
        self.datos_cambiados.emit()
        if era_nuevo:
            self.nuevo()  # listo para dar de alta el siguiente
        else:
            self.seleccionar(id_)
            self.editar(id_)

    def _alternar_estado(self) -> None:
        if self.id_actual is None:
            return
        activo = not self.esta_activo(self.id_actual)
        self.cambiar_estado(self.id_actual, activo)
        self.aviso.emit(self._participio("activad" if activo else "desactivad"))
        id_ = self.id_actual
        self.recargar()
        self.datos_cambiados.emit()
        if id_ in self.ids_en_lista():
            self.seleccionar(id_)
            self.editar(id_)
        else:
            self.nuevo()

    def _eliminar(self) -> None:
        if self.id_actual is None:
            return
        nombre = self.descripcion_actual()
        if not self.confirmar(f"¿Eliminar {self.singular} «{nombre}»? No se puede deshacer."):
            return
        try:
            self.eliminar(self.id_actual)
        except ValueError as e:
            self._mostrar_error(str(e))
            return
        self.aviso.emit(f"Se eliminó «{nombre}».")
        self.recargar()
        self.datos_cambiados.emit()
        self.nuevo()

    def descripcion_actual(self) -> str:
        for r in range(self.tabla.rowCount()):
            if self.tabla.item(r, 0).data(Qt.UserRole) == self.id_actual:
                return self.tabla.item(r, 0).text()
        return ""

    def _mostrar_error(self, texto: str) -> None:
        self.lbl_error.setText(texto)
        self.lbl_error.setVisible(bool(texto))
