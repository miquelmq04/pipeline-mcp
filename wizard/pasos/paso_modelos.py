import tkinter as tk
from tkinter import ttk

from wizard.logica.modelos import (
    ACCESO_CLI,
    ACCESO_OPENAI,
    NOMBRES_ACCESO,
    PREAJUSTES_DIRECTORA,
    PREAJUSTES_EJECUTORA,
    acceso_de_config,
    construir_config,
    validar_config,
)
from wizard.pasos.base import Paso

# Campos que usa cada tipo de acceso (los demás se desactivan).
_CAMPOS_POR_ACCESO = {
    ACCESO_OPENAI: {"modelo", "base_url", "key_env"},
    ACCESO_CLI: {"modelo", "orden"},
}


class SelectorModelo(ttk.LabelFrame):
    def __init__(self, master, texto: str, preajustes: list, config_inicial: dict, al_cambiar) -> None:
        super().__init__(master, text=texto, padding=8)
        self.preajustes = preajustes
        self._al_cambiar = al_cambiar
        self.columnconfigure(1, weight=1)

        self.var_preajuste = tk.StringVar(master=self)
        self.var_acceso = tk.StringVar(master=self)
        self.var_modelo = tk.StringVar(master=self)
        self.var_base_url = tk.StringVar(master=self)
        self.var_key_env = tk.StringVar(master=self)
        self.var_orden = tk.StringVar(master=self)

        ttk.Label(self, text="Preajuste").grid(row=0, column=0, sticky="w", padx=(0, 8), pady=2)
        self.combo_preajuste = ttk.Combobox(
            self, textvariable=self.var_preajuste, state="readonly",
            values=[p.nombre for p in preajustes],
        )
        self.combo_preajuste.grid(row=0, column=1, sticky="ew", pady=2)
        self.combo_preajuste.bind(
            "<<ComboboxSelected>>",
            lambda _e: self.seleccionar_preajuste(self.combo_preajuste.current()),
        )

        ttk.Label(self, text="Acceso").grid(row=1, column=0, sticky="w", padx=(0, 8), pady=2)
        ttk.Combobox(
            self, textvariable=self.var_acceso, state="readonly",
            values=list(NOMBRES_ACCESO.values()),
        ).grid(row=1, column=1, sticky="ew", pady=2)

        self.entradas: dict[str, ttk.Entry] = {}
        for fila, (clave, etiqueta, var) in enumerate(
            [
                ("modelo", "Modelo", self.var_modelo),
                ("base_url", "URL base", self.var_base_url),
                ("key_env", "Variable de la clave", self.var_key_env),
                ("orden", "Orden", self.var_orden),
            ],
            start=2,
        ):
            ttk.Label(self, text=etiqueta).grid(row=fila, column=0, sticky="w", padx=(0, 8), pady=2)
            entrada = ttk.Entry(self, textvariable=var)
            entrada.grid(row=fila, column=1, sticky="ew", pady=2)
            self.entradas[clave] = entrada

        self.etiqueta_errores = ttk.Label(self, text="", foreground="#c62828", justify="left")
        self.etiqueta_errores.grid(row=6, column=0, columnspan=2, sticky="w")
        ttk.Label(
            self,
            text="Solo se guarda el nombre de la variable de entorno, nunca la clave.",
            foreground="#555555",
        ).grid(row=7, column=0, columnspan=2, sticky="w")

        self._rellenar(config_inicial)
        nombre = next((p.nombre for p in preajustes if p.config and p.config == config_inicial), "Personalizado")
        self.var_preajuste.set(nombre)

        for var in (self.var_acceso, self.var_modelo, self.var_base_url, self.var_key_env, self.var_orden):
            var.trace_add("write", self._cambiado)
        self._actualizar_campos()
        self.etiqueta_errores.config(text="\n".join(self.errores()))

    def _rellenar(self, config: dict) -> None:
        self.var_acceso.set(NOMBRES_ACCESO[acceso_de_config(config)])
        self.var_modelo.set(config.get("model", ""))
        self.var_base_url.set(config.get("base_url", ""))
        self.var_key_env.set(config.get("key_env", ""))
        self.var_orden.set(config.get("command", ""))

    def acceso(self) -> str:
        visible = self.var_acceso.get()
        return next(k for k, v in NOMBRES_ACCESO.items() if v == visible)

    def seleccionar_preajuste(self, indice: int) -> None:
        preajuste = self.preajustes[indice]
        self.var_preajuste.set(preajuste.nombre)
        if preajuste.config:
            self._rellenar(preajuste.config)
        self._cambiado()

    def config(self) -> dict:
        return construir_config(
            self.acceso(), self.var_modelo.get(), self.var_base_url.get(),
            self.var_key_env.get(), self.var_orden.get(),
        )

    def errores(self) -> list[str]:
        return validar_config(self.config())

    def _actualizar_campos(self) -> None:
        usados = _CAMPOS_POR_ACCESO.get(self.acceso(), {"modelo"})
        for clave, entrada in self.entradas.items():
            entrada.state(["!disabled"] if clave in usados else ["disabled"])

    def _cambiado(self, *args) -> None:
        self._actualizar_campos()
        self.etiqueta_errores.config(text="\n".join(self.errores()))
        self._al_cambiar()


class PasoModelos(Paso):
    titulo = "Modelos"

    def construir(self) -> None:
        ttk.Label(
            self,
            text=(
                "La directora planifica y revisa (conviene un modelo fuerte). "
                "La ejecutora programa las issues (conviene un modelo barato)."
            ),
            wraplength=700,
            justify="left",
        ).pack(anchor="w", pady=(0, 8))
        self.selector_directora = SelectorModelo(
            self, "Directora (planifica)", PREAJUSTES_DIRECTORA, self.estado.planner, self._cambiado
        )
        self.selector_directora.pack(fill="x", pady=6)
        self.selector_ejecutora = SelectorModelo(
            self, "Ejecutora (programa)", PREAJUSTES_EJECUTORA, self.estado.executor, self._cambiado
        )
        self.selector_ejecutora.pack(fill="x", pady=6)

    def _cambiado(self) -> None:
        # Los selectores se crean uno detrás de otro: puede que aún falte alguno.
        if not hasattr(self, "selector_ejecutora"):
            return
        if not self.selector_directora.errores():
            self.estado.planner = self.selector_directora.config()
        if not self.selector_ejecutora.errores():
            self.estado.executor = self.selector_ejecutora.config()
        self.notificar_cambio()

    def puede_avanzar(self) -> bool:
        return not self.selector_directora.errores() and not self.selector_ejecutora.errores()
