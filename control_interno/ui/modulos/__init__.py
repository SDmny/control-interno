"""Un archivo por módulo. Para agregar uno: créalo y súmalo a MODULOS."""
from .concentrado_anual import ConcentradoAnual
from .corte_mes import CorteMes
from .estado_resultados import EstadoResultados
from .faltantes import Faltantes
from .migracion import Migracion
from .registro_diario import RegistroDiario
from .reportes import Reportes

MODULOS = [
    RegistroDiario,
    CorteMes,
    ConcentradoAnual,
    Faltantes,
    EstadoResultados,
    Reportes,
    Migracion,
]
