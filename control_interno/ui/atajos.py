"""Mapa de atajos de teclado (RF-36): el único lugar donde se listan.

De aquí salen la ventana de F1 (Ayuda › Atajos de teclado) y la tabla de
docs/proceso-desarrollo.md (una prueba revisa que sean iguales). Para ver la tabla:

    python -m control_interno.ui.atajos

Cada renglón es (tecla, acción, dónde). "Dónde" es "Todo el programa", "Pantallas de captura"
o los títulos de las pantallas separados por coma.
"""
from typing import NamedTuple

from control_interno import config

GENERAL = "Todo el programa"
CAPTURA = "Pantallas de captura"


class Atajo(NamedTuple):
    tecla: str
    accion: str
    donde: str

    def aplica_a(self, titulo: str) -> bool:
        """True si el atajo se usa en la pantalla con ese título."""
        return titulo in [d.strip() for d in self.donde.split(",")]


ATAJOS: list[Atajo] = [
    # --- todo el programa ----------------------------------------------------------------
    Atajo("Alt (presionar y soltar)", "Mostrar las pistas: la letra o número de cada menú, módulo y "
          "botón. Esc regresa un nivel; Alt otra vez o un clic las oculta", GENERAL),
    Atajo("F1", "Ver esta lista de atajos", GENERAL),
    Atajo("Ctrl+1 a Ctrl+7", "Ir al módulo: 1 Registro diario, 2 Corte del mes, 3 Concentrado anual, "
          "4 Faltantes, 5 Estado de resultados, 6 Reportes, 7 Importar y exportar", GENERAL),
    Atajo("Ctrl+Tab", "Cambiar entre la vista Empresa (Vista general) y la última sucursal", GENERAL),
    Atajo("Ctrl+Shift+Tab", "Pasar a la siguiente sucursal", GENERAL),
    Atajo("Alt+letra subrayada", "Menús, botones y filtros (Alt+E Empresa, Alt+C Catálogos, "
          "Alt+I Cierre, Alt+R Respaldos, Alt+O Configuración, Alt+U Ayuda)", GENERAL),
    Atajo("Alt+E, D", "Datos de la empresa (Alt+E, P: perfil del contador)", GENERAL),
    Atajo("Alt+C, S / T / C", "Catálogos: sucursales / turnos / cajeros", GENERAL),
    Atajo("Ctrl+B", "Respaldos › Respaldar ahora (con la pantalla abierta, respalda)", GENERAL),
    Atajo("Ctrl+,", "Configuración (Ctrl+S guarda y aplica, Esc descarta)", GENERAL),
    Atajo("Ctrl+L", "Bloquear el programa (pide la contraseña para seguir)", GENERAL),
    Atajo("Enter o S / Esc o N", "Ventanas de sí/no: Enter = botón marcado, S = sí, N o Esc = no",
          GENERAL),
    # --- comunes a las pantallas de captura -----------------------------------------------
    Atajo("Ctrl+S", "Guardar (en el formulario o en la ventana emergente)", CAPTURA),
    Atajo("Esc", "Cancelar o cerrar la ventana emergente sin guardar", CAPTURA),
    Atajo("Ctrl+N", "Nuevo registro", CAPTURA),
    Atajo("Enter en un campo", "Pasar al siguiente campo, como en Excel", CAPTURA),
    Atajo("Enter / F2 en la tabla", "Abrir la fila seleccionada para editar", CAPTURA),
    Atajo("Supr en la tabla", "Eliminar el registro seleccionado (con confirmación; Enter = no)",
          CAPTURA),
    # --- por pantalla ---------------------------------------------------------------------
    Atajo("Ctrl+T", "Cambiar entre vista lateral y tabla completa",
          "Registro diario, Faltantes de caja, Estado de resultados"),
    Atajo("Alt+← / Alt+→", "Mes anterior o siguiente (en Concentrado anual, año)",
          "Registro diario, Corte del mes, Concentrado anual, Faltantes de caja, Estado de resultados, "
          "Reportes, Cierre de ejercicio"),
    Atajo("Ctrl+F", "Ir a los filtros",
          "Corte del mes, Concentrado anual, Faltantes de caja, Estado de resultados, Reportes, "
          "Cierre de ejercicio"),
    Atajo("Ctrl+E", "Exportar a Excel la vista actual",
          "Corte del mes, Concentrado anual, Faltantes de caja"),
    Atajo("Espacio en la tabla", "Marcar o desmarcar la casilla de las filas seleccionadas",
          "Faltantes de caja"),
    Atajo("Ctrl+M / Ctrl+Shift+M", "Marcar como atendido / por atender", "Faltantes de caja"),
    Atajo("Ctrl+O", "Ver el corte de la incidencia en Registro diario", "Faltantes de caja"),
    Atajo("Enter / F2 en el concentrado",
          "Abrir el mes de la celda (o capturar el gasto en la vista de gastos)", "Concentrado anual"),
    Atajo("Ctrl+G o Ctrl+P", "Generar el documento", "Estado de resultados"),
    Atajo("Ctrl+R", "Restaurar las cifras calculadas", "Estado de resultados"),
    Atajo("Ctrl+G o Ctrl+P", "Generar el reporte elegido", "Reportes"),
    Atajo("Ctrl+S / Esc", "Guardar o descartar los datos de llenado (Esc dentro de una celda solo "
          "cancela esa celda)", "Reportes"),
    Atajo("Enter en una celda de llenado",
          "Guardar la celda y pasar a la siguiente (al final del renglón, al siguiente renglón)",
          "Reportes"),
    Atajo("Ctrl+N / Supr", "Ir al renglón vacío del final / quitar los renglones seleccionados",
          "Reportes"),
    Atajo("Ctrl+Shift+C", "Copiar los renglones del mes anterior a la pestaña actual", "Reportes"),
    Atajo("Ctrl+PgDn / Ctrl+PgUp", "Pestaña de llenado siguiente o anterior", "Reportes"),
    Atajo("Ctrl+Shift+G / Ctrl+H",
          "Panel de gráficas / documentos generados (Enter abre el documento)", "Reportes"),
    Atajo("Ctrl+R / Ctrl+Shift+R", "Restaurar desde un archivo / el respaldo elegido en la lista",
          "Respaldos"),
    Atajo("Ctrl+O", "Abrir la carpeta del respaldo elegido", "Respaldos"),
    Atajo("Ctrl+Enter", "Cerrar hasta el fin del mes elegido",
          "Cierre de ejercicio"),
    Atajo("Ctrl+S / Esc / Ctrl+Shift+K",
          "Guardar la tarjeta del cursor / descartar / nueva clave de recuperación",
          "Perfil del contador"),
    Atajo("Enter / Alt+O / Esc",
          "Entrar / ¿Olvidó su contraseña? / regresar del restablecimiento", "Acceso"),
    Atajo("Alt+S o Ctrl+Enter / Alt+A", "Siguiente / anterior (Enter pasa de campo en campo; Supr "
          "quita una sucursal nueva)", "Asistente de primer uso"),
    Atajo("Ctrl+Shift+C / Ctrl+Shift+S", "Copiar / guardar en archivo (Alt+Y = ya la guardé)",
          "Clave de recuperación"),
]
if not config.PEDIR_CONTRASENA:  # primera fase: sin acceso, bloqueo ni clave de recuperación
    ATAJOS = [a for a in ATAJOS if a.tecla != "Ctrl+L"
              and a.donde not in ("Perfil del contador", "Acceso", "Clave de recuperación")]
    ATAJOS.append(Atajo("Ctrl+S / Esc", "Guardar los datos / descartar", "Perfil del contador"))


def para_pantalla(titulo: str | None) -> list[Atajo]:
    """Los atajos ordenados para F1: primero los de la pantalla abierta, luego los demás."""
    if not titulo:
        return list(ATAJOS)
    propios = [a for a in ATAJOS if a.aplica_a(titulo)]
    return propios + [a for a in ATAJOS if a not in propios]


def tabla_markdown() -> str:
    """La tabla tal como va en docs/proceso-desarrollo.md."""
    renglones = ["| Tecla | Acción | Dónde |", "|---|---|---|"]
    renglones += [f"| {a.tecla} | {a.accion} | {a.donde} |" for a in ATAJOS]
    return "\n".join(renglones)


if __name__ == "__main__":
    print(tabla_markdown())
