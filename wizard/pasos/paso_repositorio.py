import tkinter as tk
from tkinter import filedialog, ttk

from wizard.logica.requisitos import (
    Comprobacion,
    comprobar_requisitos,
    crear_commit_inicial,
    obtener_raiz_repo,
    todo_correcto,
)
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

        self.boton_commit = ttk.Button(
            self, text="Crear commit inicial", command=self.crear_commit
        )
        self.etiqueta_error_commit = ttk.Label(
            self, text="", foreground="#c62828", wraplength=640, justify="left"
        )
        self.etiqueta_error_commit.pack(anchor="w", pady=(4, 0))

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
            self.etiqueta_error_commit.config(text="")
            self.mostrar_resultados([])
            self.notificar_cambio()

    def comprobar(self) -> None:
        self.etiqueta_error_commit.config(text="")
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
        self._actualizar_boton_commit()

    def _actualizar_boton_commit(self) -> None:
        nombres = {c.nombre: c.ok for c in self.resultados}
        if (
            nombres.get("Repositorio git") is True
            and nombres.get("Primer commit") is False
        ):
            self.boton_commit.pack(
                anchor="w", pady=(8, 0), before=self.etiqueta_error_commit
            )
        else:
            self.boton_commit.pack_forget()

    def crear_commit(self) -> None:
        ruta = self.var_ruta.get().strip()
        ok, mensaje = crear_commit_inicial(ruta)
        self.comprobar()
        if not ok:
            self.etiqueta_error_commit.config(
                text=f"No se ha podido crear el commit inicial: {mensaje}"
            )

    def puede_avanzar(self) -> bool:
        return self.estado.requisitos_ok
