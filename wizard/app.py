import tkinter as tk
from tkinter import ttk

from wizard.logica.estado import EstadoAsistente
from wizard.logica.navegacion import Navegador
from wizard.pasos.base import Paso
from wizard.pasos.paso_archivos import PasoArchivos
from wizard.pasos.paso_claves import PasoClaves
from wizard.pasos.paso_diagnostico import PasoDiagnostico
from wizard.pasos.paso_ejecutar import PasoEjecutar
from wizard.pasos.paso_modelos import PasoModelos
from wizard.pasos.paso_repositorio import PasoRepositorio
from wizard.pasos.paso_tests import PasoTests

PASOS: list[type[Paso]] = [
    PasoRepositorio,
    PasoModelos,
    PasoTests,
    PasoArchivos,
    PasoClaves,
    PasoDiagnostico,
    PasoEjecutar,
]


class Asistente(tk.Tk):
    def __init__(self, pasos: list[type[Paso]] | None = None) -> None:
        super().__init__()
        self.title("Asistente del pipeline")
        self.geometry("820x720")
        self.minsize(720, 600)
        clases = pasos if pasos is not None else PASOS
        self.estado = EstadoAsistente()
        self.navegador = Navegador(len(clases))

        self.etiqueta_titulo = ttk.Label(self, font=("Segoe UI", 14, "bold"))
        self.etiqueta_titulo.pack(fill="x", padx=16, pady=(16, 0))

        self.contenedor = ttk.Frame(self)
        self.contenedor.rowconfigure(0, weight=1)
        self.contenedor.columnconfigure(0, weight=1)

        barra = ttk.Frame(self, padding=8)
        barra.pack(fill="x", side="bottom")
        self.boton_siguiente = ttk.Button(
            barra, text="Siguiente >", command=self.ir_siguiente
        )
        self.boton_siguiente.pack(side="right")
        self.boton_anterior = ttk.Button(
            barra, text="< Anterior", command=self.ir_anterior
        )
        self.boton_anterior.pack(side="right", padx=(0, 8))

        self.contenedor.pack(fill="both", expand=True)

        self.pasos = [
            cls(self.contenedor, self.estado, self.actualizar_botones)
            for cls in clases
        ]
        for paso in self.pasos:
            paso.grid(row=0, column=0, sticky="nsew")

        self.mostrar_paso_actual()

    @property
    def paso_actual(self) -> Paso:
        return self.pasos[self.navegador.indice]

    def mostrar_paso_actual(self) -> None:
        paso = self.paso_actual
        paso.tkraise()
        paso.al_mostrar()
        self.etiqueta_titulo.config(
            text=(
                f"Paso {self.navegador.indice + 1} de {self.navegador.total}: "
                f"{paso.titulo}"
            )
        )
        self.actualizar_botones()

    def actualizar_botones(self) -> None:
        if self.navegador.es_primero:
            self.boton_anterior.state(["disabled"])
        else:
            self.boton_anterior.state(["!disabled"])
        self.boton_siguiente.config(text="Finalizar" if self.navegador.es_ultimo else "Siguiente >")
        if self.paso_actual.puede_avanzar():
            self.boton_siguiente.state(["!disabled"])
        else:
            self.boton_siguiente.state(["disabled"])

    def ir_siguiente(self) -> None:
        if not self.paso_actual.puede_avanzar():
            return
        if self.navegador.es_ultimo:
            self.destroy()
            return
        self.navegador.avanzar()
        self.mostrar_paso_actual()

    def ir_anterior(self) -> None:
        if self.navegador.es_primero:
            return
        self.navegador.retroceder()
        self.mostrar_paso_actual()


def main() -> None:
    app = Asistente()
    app.mainloop()
