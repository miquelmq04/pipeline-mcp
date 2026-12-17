import tkinter as tk
from tkinter import filedialog, ttk

from wizard.logica.requisitos import Comprobacion, comprobar_requisitos, obtener_raiz_repo, todo_correcto
from wizard.pasos.base import Paso


class PasoRepositorio(Paso):
    titulo = "Repositorio y requisitos"

    def construir(self) -> None:
        ttk.Label(
            self,
            text=(
                "Elige la carpeta del repositorio donde quieres configurar el "
                "pipeline y pulsa «Comprobar»."
            ),
            wraplength=640,
            justify="left",
        ).pack(anchor="w", pady=(0, 12))

        fila = ttk.Frame(self)
        fila.pack(fill="x")
        self.var_ruta = tk.StringVar(master=self, value=self.estado.ruta_repo)
        self.entrada_ruta = ttk.Entry(fila, textvariable=self.var_ruta)
        self.entrada_ruta.pack(side="left", fill="x", expand=True)
        ttk.Button(fila, text="Examinar…", command=self.examinar).pack(
            side="left", padx=(8, 0)
        )

        self.boton_comprobar = ttk.Button(
            self, text="Comprobar", command=self.comprobar
        )
        self.boton_comprobar.pack(anchor="w", pady=12)

        self.marco_resultados = ttk.Frame(self)
        self.marco_resultados.pack(fill="both", expand=True)

        self.etiqueta_raiz = ttk.Label(self, text="", wraplength=640, justify="left")
        self.etiqueta_raiz.pack(anchor="w", pady=(8, 0))

        self.resultados: list[Comprobacion] = []

        self.var_ruta.trace_add("write", self._ruta_cambiada)

    def examinar(self) -> None:
        carpeta = filedialog.askdirectory(
            parent=self,
            title="Elige la carpeta del repositorio",
            mustexist=True,
        )
        if carpeta:
            self.var_ruta.set(carpeta)

    def _ruta_cambiada(self, *args) -> None:
        if (
            self.var_ruta.get().strip() != self.estado.ruta_repo
            or not self.resultados
        ):
            self.estado.requisitos_ok = False
            self.estado.raiz_repo = ""
            self.etiqueta_raiz.config(text="")
            self.mostrar_resultados([])
            self.notificar_cambio()

    def comprobar(self) -> None:
        ruta = self.var_ruta.get().strip()
        resultados = comprobar_requisitos(ruta)
        self.estado.ruta_repo = ruta
        self.mostrar_resultados(resultados)
        self.estado.requisitos_ok = todo_correcto(resultados)
        if self.estado.requisitos_ok:
            raiz = obtener_raiz_repo(ruta)
            self.estado.raiz_repo = raiz or ruta
            self.etiqueta_raiz.config(
                text=f"Raíz del repositorio: {self.estado.raiz_repo}"
            )
        else:
            self.estado.raiz_repo = ""
            self.etiqueta_raiz.config(text="")
        self.notificar_cambio()

    def mostrar_resultados(self, resultados: list[Comprobacion]) -> None:
        for hijo in self.marco_resultados.winfo_children():
            hijo.destroy()
        self.resultados = list(resultados)
        for c in self.resultados:
            ttk.Label(
                self.marco_resultados,
                text=f"{'✔' if c.ok else '✘'} {c.nombre}: {c.detalle}",
                foreground="#1a7f37" if c.ok else "#c62828",
                wraplength=640,
                justify="left",
            ).pack(anchor="w", pady=2)

    def puede_avanzar(self) -> bool:
        return self.estado.requisitos_ok
