"""Un archivo por módulo.

MODULOS: pestañas fijas de la ventana (el trabajo diario).
CATALOGOS: pantallas que se abren desde el menú superior en su propia página (con "Volver").
Para agregar una pantalla: créala heredando de base.Pantalla y súmala a la lista que toque.
"""
from .cajeros import PantallaCajeros
from .cierre import PantallaCierre
from .concentrado_anual import ConcentradoAnual
from .configuracion import PantallaConfiguracion
from .corte_mes import CorteMes
from .empresa import PantallaEmpresa
from .estado_resultados import EstadoResultados
from .faltantes import Faltantes
from .migracion import Migracion
from .perfil import PantallaPerfil
from .registro_diario import RegistroDiario
from .reportes import Reportes
from .respaldos import PantallaRespaldos
from .sucursales import PantallaSucursales
from .turnos import PantallaTurnos

MODULOS = [
    RegistroDiario,
    CorteMes,
    ConcentradoAnual,
    Faltantes,
    EstadoResultados,
    Reportes,
    Migracion,
]

# Opción del menú -> pantalla (RF-08).
CATALOGOS = {
    "Datos de la empresa": PantallaEmpresa,
    "Perfil del contador": PantallaPerfil,
    "Sucursales": PantallaSucursales,
    "Turnos": PantallaTurnos,
    "Cajeros": PantallaCajeros,
    "Cerrar ejercicio": PantallaCierre,
    "Respaldar ahora": PantallaRespaldos,
    "Restaurar respaldo": PantallaRespaldos,
    "Parámetros del sistema": PantallaConfiguracion,
}
