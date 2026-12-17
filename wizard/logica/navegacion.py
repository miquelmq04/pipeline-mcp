"""Lógica de navegación Anterior/Siguiente sin dependencias de interfaz."""


class Navegador:
    """Navegador de pasos con índice acotado entre 0 y total - 1."""

    def __init__(self, total: int):
        if total < 1:
            raise ValueError("Hace falta al menos un paso.")
        self.total = total
        self.indice = 0

    @property
    def es_primero(self) -> bool:
        return self.indice == 0

    @property
    def es_ultimo(self) -> bool:
        return self.indice == self.total - 1

    def avanzar(self) -> int:
        if not self.es_ultimo:
            self.indice += 1
        return self.indice

    def retroceder(self) -> int:
        if not self.es_primero:
            self.indice -= 1
        return self.indice
