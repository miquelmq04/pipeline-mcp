"""Estado compartido entre los pasos del asistente."""

from dataclasses import dataclass


@dataclass
class EstadoAsistente:
    """Datos compartidos entre los pasos del asistente.

    No guardar nunca claves de API en este estado.
    """

    ruta_repo: str = ""
    requisitos_ok: bool = False
