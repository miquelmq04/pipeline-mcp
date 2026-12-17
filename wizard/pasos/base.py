import tkinter as tk
from tkinter import ttk
from typing import Callable

from wizard.logica.estado import EstadoAsistente


class Paso(ttk.Frame):
    titulo: str = "Paso"

    def __init__(
        self,
        master,
        estado: EstadoAsistente,
        al_cambiar: Callable[[], None],
    ) -> None:
        super().__init__(master, padding=16)
        self.estado = estado
        self._al_cambiar = al_cambiar
        self.construir()

    def construir(self) -> None:
        pass

    def al_mostrar(self) -> None:
        pass

    def puede_avanzar(self) -> bool:
        return True

    def notificar_cambio(self) -> None:
        self._al_cambiar()


class PasoEnConstruccion(Paso):
    titulo = "En construcción"

    def construir(self) -> None:
        ttk.Label(self, text="Este paso todavía no está disponible.").pack(anchor="w")
