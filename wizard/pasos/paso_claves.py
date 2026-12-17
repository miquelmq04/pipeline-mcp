import tkinter as tk
from tkinter import ttk

from wizard.logica.entorno import (
    anadir_env_a_gitignore,
    aviso_anthropic,
    env_ignorado,
    estado_variables,
    instrucciones_env,
)
from wizard.logica.modelos import usa_suscripcion, variables_necesarias
from wizard.pasos.base import Paso


class PasoClaves(Paso):
    titulo = "Claves y .gitignore"

    def construir(self) -> None:
        fila = ttk.Frame(self)
        fila.pack(fill="x")
        self.etiqueta_gitignore = ttk.Label(fila, text="", wraplength=520, justify="left")
        self.etiqueta_gitignore.pack(side="left")
        self.boton_gitignore = ttk.Button(fila, text="Añadir .env a .gitignore", command=self.anadir_gitignore)
        self.boton_gitignore.pack(side="right")

        ttk.Label(self, text="Claves que necesitan los modelos elegidos:").pack(anchor="w", pady=(12, 2))
        self.marco_variables = ttk.Frame(self)
        self.marco_variables.pack(fill="x")
        self.etiqueta_aviso = ttk.Label(self, text="", foreground="#c62828", wraplength=700, justify="left")
        self.etiqueta_aviso.pack(anchor="w", pady=(8, 0))
        self.texto_instrucciones = tk.Text(self, height=7, wrap="word", state="disabled")
        self.texto_instrucciones.pack(fill="both", expand=True, pady=(8, 0))
        self.ignorado = None

    def refrescar(self) -> None:
        raiz = self.estado.raiz()
        self.ignorado = env_ignorado(raiz)
        if self.ignorado is True:
            self.etiqueta_gitignore.config(text="✔ .env está en .gitignore.", foreground="#1a7f37")
            self.boton_gitignore.state(["disabled"])
        else:
            texto = (
                "✘ .env no está ignorado por git: tus claves podrían subirse al repositorio."
                if self.ignorado is False
                else "No se ha podido comprobar .gitignore."
            )
            self.etiqueta_gitignore.config(text=texto, foreground="#c62828")
            self.boton_gitignore.state(["!disabled"])

        for hijo in self.marco_variables.winfo_children():
            hijo.destroy()
        nombres = variables_necesarias(self.estado.planner, self.estado.executor)
        for v in estado_variables(nombres, raiz):
            if v.en_entorno:
                texto, color = f"✔ {v.nombre}: definida en el entorno", "#1a7f37"
            elif v.en_env:
                texto, color = f"✔ {v.nombre}: definida en .env", "#1a7f37"
            else:
                texto, color = f"✘ {v.nombre}: no definida", "#c62828"
            ttk.Label(self.marco_variables, text=texto, foreground=color).pack(anchor="w")
        if not nombres:
            ttk.Label(self.marco_variables, text="No hace falta ninguna clave.").pack(anchor="w")

        self.etiqueta_aviso.config(text=aviso_anthropic(usa_suscripcion(self.estado.planner, self.estado.executor)))
        self.texto_instrucciones.config(state="normal")
        self.texto_instrucciones.delete("1.0", "end")
        self.texto_instrucciones.insert("1.0", instrucciones_env(nombres))
        self.texto_instrucciones.config(state="disabled")

    def al_mostrar(self) -> None:
        self.refrescar()

    def anadir_gitignore(self) -> None:
        try:
            anadir_env_a_gitignore(self.estado.raiz())
        except OSError as e:
            self.etiqueta_gitignore.config(text=f"No se ha podido escribir .gitignore: {e}")
            return
        self.refrescar()

    def puede_avanzar(self) -> bool:
        return True
