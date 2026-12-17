import tkinter as tk
from tkinter import ttk

from wizard.logica.entorno import (
    anadir_env_a_gitignore,
    aviso_anthropic,
    env_ignorado,
    estado_variables,
    guardar_claves_env,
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
        self.entradas: dict[str, ttk.Entry] = {}
        fila_guardar = ttk.Frame(self)
        fila_guardar.pack(fill="x", pady=(6, 0))
        self.boton_guardar = ttk.Button(fila_guardar, text="Guardar en .env", command=self.guardar)
        self.boton_guardar.pack(side="left")
        self.etiqueta_guardado = ttk.Label(fila_guardar, text="", wraplength=560, justify="left")
        self.etiqueta_guardado.pack(side="left", padx=(8, 0))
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
        self.entradas = {}
        nombres = variables_necesarias(self.estado.planner, self.estado.executor)
        for fila, v in enumerate(estado_variables(nombres, raiz)):
            if v.en_entorno:
                texto, color = f"✔ {v.nombre}: definida en el entorno", "#1a7f37"
            elif v.en_env:
                texto, color = f"✔ {v.nombre}: definida en .env", "#1a7f37"
            else:
                texto, color = f"✘ {v.nombre}: no definida", "#c62828"
            ttk.Label(self.marco_variables, text=texto, foreground=color).grid(row=2 * fila, column=0, sticky="w")
            entrada = ttk.Entry(self.marco_variables, show="•", width=40)
            entrada.grid(row=2 * fila, column=1, sticky="w", padx=(8, 0))
            self.entradas[v.nombre] = entrada
            if v.en_entorno:
                ttk.Label(
                    self.marco_variables,
                    text=(
                        f"Aviso: {v.nombre} también está definida en el entorno; el orquestador usará "
                        "la del entorno y no la del .env."
                    ),
                    foreground="#b26a00",
                    wraplength=640,
                    justify="left",
                ).grid(row=2 * fila + 1, column=0, columnspan=2, sticky="w")
        if not nombres:
            ttk.Label(self.marco_variables, text="No hace falta ninguna clave.").grid(row=0, column=0, sticky="w")
            self.boton_guardar.state(["disabled"])
        else:
            self.boton_guardar.state(["!disabled"])

        self.etiqueta_aviso.config(text=aviso_anthropic(usa_suscripcion(self.estado.planner, self.estado.executor)))
        self.texto_instrucciones.config(state="normal")
        self.texto_instrucciones.delete("1.0", "end")
        self.texto_instrucciones.insert("1.0", instrucciones_env(nombres))
        self.texto_instrucciones.config(state="disabled")

    def al_mostrar(self) -> None:
        self.refrescar()

    def guardar(self) -> None:
        raiz = self.estado.raiz()
        claves = {nombre: e.get() for nombre, e in self.entradas.items()}
        if not any(v.strip() for v in claves.values()):
            self.etiqueta_guardado.config(text="Escribe al menos una clave.")
            return
        if env_ignorado(raiz) is not True:
            try:
                anadir_env_a_gitignore(raiz)
            except OSError as e:
                self.etiqueta_guardado.config(text=f"No se ha podido escribir .gitignore: {e}")
                return
            if env_ignorado(raiz) is not True:
                self.etiqueta_guardado.config(text="git sigue sin ignorar .env: no se ha guardado nada.")
                self.refrescar()
                return
        try:
            nombres = guardar_claves_env(raiz, claves)
        except (ValueError, OSError) as e:
            self.etiqueta_guardado.config(text=f"No se ha guardado: {e}")
            return
        for e in self.entradas.values():
            e.delete(0, "end")
        claves.clear()
        self.refrescar()
        self.etiqueta_guardado.config(text="Guardado en .env: " + ", ".join(nombres))

    def anadir_gitignore(self) -> None:
        try:
            anadir_env_a_gitignore(self.estado.raiz())
        except OSError as e:
            self.etiqueta_gitignore.config(text=f"No se ha podido escribir .gitignore: {e}")
            return
        self.refrescar()

    def puede_avanzar(self) -> bool:
        return True
