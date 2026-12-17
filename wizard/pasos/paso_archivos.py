import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

from wizard.logica.configuracion import (
    escribir_archivos,
    existe_claude_md,
    existe_pipeline,
    generar_pipeline,
    pipeline_a_texto,
    plantilla_claude_md,
)
from wizard.pasos.base import Paso


class PasoArchivos(Paso):
    titulo = "Archivos"

    def construir(self) -> None:
        ttk.Label(self, text="Vista previa de pipeline.json (no contiene claves):").pack(anchor="w")
        self.texto_pipeline = tk.Text(self, height=10, wrap="none", state="disabled")
        self.texto_pipeline.pack(fill="x", pady=(2, 8))

        self.etiqueta_claude = ttk.Label(self, text="")
        self.etiqueta_claude.pack(anchor="w")
        self.marco_claude = ttk.LabelFrame(self, text="CLAUDE.md de partida (puedes editarlo)", padding=4)
        self.texto_claude_md = tk.Text(self.marco_claude, height=7)
        self.texto_claude_md.pack(fill="both", expand=True)
        self.var_crear_claude_md = tk.BooleanVar(master=self, value=True)
        ttk.Checkbutton(self.marco_claude, text="Crear CLAUDE.md", variable=self.var_crear_claude_md).pack(anchor="w")

        self.pie = ttk.Frame(self)
        self.pie.pack(fill="x", side="bottom", pady=(8, 0))
        self.boton_escribir = ttk.Button(self.pie, text="Escribir archivos", command=self.escribir)
        self.boton_escribir.pack(side="left")
        self.etiqueta_resultado = ttk.Label(self.pie, text="", wraplength=560, justify="left")
        self.etiqueta_resultado.pack(side="left", padx=(8, 0))
        self.archivos_escritos = False

    def texto_generado(self) -> str:
        return pipeline_a_texto(
            generar_pipeline(
                self.estado.test_command,
                self.estado.planner,
                self.estado.executor,
                self.estado.precios,
                self.estado.budget_usd,
            )
        )

    def _claude_visible(self) -> bool:
        return bool(self.marco_claude.winfo_manager())

    def al_mostrar(self) -> None:
        self.texto_pipeline.config(state="normal")
        self.texto_pipeline.delete("1.0", "end")
        self.texto_pipeline.insert("1.0", self.texto_generado())
        self.texto_pipeline.config(state="disabled")

        raiz = self.estado.raiz()
        if existe_claude_md(raiz):
            self.marco_claude.pack_forget()
            self.etiqueta_claude.config(text="Ya existe CLAUDE.md: no se modificará.")
        else:
            self.etiqueta_claude.config(text="No hay CLAUDE.md en el repositorio: se propone uno de partida.")
            self.marco_claude.pack(fill="both", expand=True, after=self.etiqueta_claude)
            if self.texto_claude_md.get("1.0", "end").strip() == "":
                self.texto_claude_md.insert(
                    "1.0", plantilla_claude_md(Path(raiz).name or "Proyecto", self.estado.test_command)
                )
        self.notificar_cambio()

    def escribir(self, confirmar=None) -> None:
        if confirmar is None:
            confirmar = lambda: messagebox.askyesno(  # noqa: E731
                "Sobrescribir", "Ya existe pipeline.json en el repositorio. ¿Quieres sobrescribirlo?", parent=self
            )
        raiz = self.estado.raiz()
        sobrescribir = False
        if existe_pipeline(raiz):
            if not confirmar():
                self.etiqueta_resultado.config(text="No se ha escrito nada.")
                return
            sobrescribir = True
        claude = None
        if self._claude_visible() and self.var_crear_claude_md.get():
            claude = self.texto_claude_md.get("1.0", "end-1c")
        try:
            rutas = escribir_archivos(raiz, self.texto_generado(), claude, sobrescribir=sobrescribir)
        except OSError as e:
            self.etiqueta_resultado.config(text=f"Error al escribir: {e}")
            return
        self.archivos_escritos = True
        self.etiqueta_resultado.config(text="Escrito: " + ", ".join(rutas))
        self.notificar_cambio()

    def puede_avanzar(self) -> bool:
        return self.archivos_escritos or existe_pipeline(self.estado.raiz())
