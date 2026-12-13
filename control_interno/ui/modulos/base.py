"""Piezas comunes de todas las pantallas.

Patrón de una pantalla:
  * hereda de Pantalla y define titulo, descripcion y requisitos;
  * recibe la conexión (self.con) y arma su contenido en construir(), dentro de self.cuerpo;
  * agrupa el contenido en tarjetas con seccion();
  * llama a repos/servicios; los errores de validación llegan como ValueError con el
    mensaje de la ERS y se muestran con mostrar_error();
  * cuando cambia datos que otras pantallas usan, emite datos_cambiados;
  * avisos cortos ("Sucursal guardada") van por aviso y salen en la barra de estado.
"""
import sqlite3

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QMessageBox, QPushButton, QVBoxLayout, QWidget

from control_interno import NOMBRE_APP


def seccion(titulo: str | None = None) -> tuple[QFrame, QVBoxLayout]:
    """Tarjeta blanca con borde suave para agrupar contenido. Regresa (marco, capa)."""
    marco = QFrame()
    marco.setProperty("rol", "seccion")
    capa = QVBoxLayout(marco)
    capa.setContentsMargins(18, 14, 18, 16)
    capa.setSpacing(10)
    if titulo:
        etiqueta = QLabel(titulo)
        etiqueta.setProperty("rol", "titulo_seccion")
        capa.addWidget(etiqueta)
    return marco, capa


def etiqueta_error() -> QLabel:
    """Renglón rojo para el mensaje de validación de un formulario (vacío = oculto)."""
    lbl = QLabel()
    lbl.setProperty("rol", "error")
    lbl.setWordWrap(True)
    lbl.hide()
    return lbl


def caja_confirmacion(padre: QWidget, pregunta: str, si: str = "&Sí",
                     si_por_defecto: bool = False) -> tuple[QMessageBox, QPushButton]:
    """Ventana de sí/no en español. La letra con & es su tecla (sin Alt). Regresa (caja, botón sí)."""
    caja = QMessageBox(QMessageBox.Question, NOMBRE_APP, pregunta, parent=padre)
    boton_si = caja.addButton(si, QMessageBox.YesRole)
    boton_no = caja.addButton("&No", QMessageBox.NoRole)
    caja.setDefaultButton(boton_si if si_por_defecto else boton_no)
    caja.setEscapeButton(boton_no)
    return caja, boton_si


class Pantalla(QWidget):
    """Base de cada módulo. Mientras no esté hecho, muestra qué requisitos cubre."""

    titulo = "Módulo"
    requisitos = ""
    descripcion = ""
    necesita_sucursal = False

    datos_cambiados = Signal()  # cambió algo que otras pantallas muestran (sucursales, turnos…)
    aviso = Signal(str)         # mensaje corto para la barra de estado

    def __init__(self, con: sqlite3.Connection | None = None, parent=None):
        super().__init__(parent)
        self.con = con
        self.contexto: int | None = None  # None = Empresa, int = id_sucursal
        capa = QVBoxLayout(self)
        capa.setContentsMargins(28, 22, 28, 22)
        capa.setSpacing(14)

        encabezado = QLabel(self.titulo)
        encabezado.setProperty("rol", "titulo")
        capa.addWidget(encabezado)
        sub = QLabel(self.descripcion)
        sub.setProperty("rol", "subtitulo")
        capa.addWidget(sub)

        self.cuerpo = QVBoxLayout()
        self.cuerpo.setSpacing(14)
        capa.addLayout(self.cuerpo, 1)
        self.construir()

    # --- para sobrescribir ---------------------------------------------
    def construir(self) -> None:
        """Arma el contenido. Por omisión, el aviso de módulo pendiente."""
        marco, capa_seccion = seccion("Estado del módulo")
        self.nota = QLabel()
        self.nota.setProperty("rol", "nota")
        self.nota.setWordWrap(True)
        capa_seccion.addWidget(self.nota)
        self.cuerpo.addWidget(marco)
        self.cuerpo.addStretch()
        self._pintar_nota()

    def recargar(self) -> None:
        """Vuelve a leer la base (otra pantalla cambió datos)."""

    def al_cambiar_contexto(self) -> None:
        if hasattr(self, "nota"):
            self._pintar_nota()

    # --- comunes -------------------------------------------------------
    def cambiar_contexto(self, id_sucursal: int | None) -> None:
        """La ventana principal llama esto cuando cambia la barra lateral (RF-08)."""
        self.contexto = id_sucursal
        self.al_cambiar_contexto()

    def confirmar(self, pregunta: str, si: str = "&Sí", si_por_defecto: bool = False) -> bool:
        """Pregunta sí/no. Se contesta con clic o con teclado: S o N, Esc = no,
        Enter = el botón por omisión (no, salvo si_por_defecto)."""
        padre = QApplication.activeModalWidget() or self  # encima de una ventana emergente abierta
        caja, boton_si = caja_confirmacion(padre, pregunta, si, si_por_defecto)
        caja.exec()
        return caja.clickedButton() is boton_si

    def _pintar_nota(self) -> None:
        if self.necesita_sucursal and self.contexto is None:
            texto = "Seleccione una sucursal en el panel lateral para continuar."
        else:
            texto = f"Pendiente de construir ({self.requisitos})."
        self.nota.setText(texto)
