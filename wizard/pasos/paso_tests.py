import tkinter as tk
from tkinter import ttk

from wizard.logica.configuracion import detectar_orden_tests, leer_numero
from wizard.pasos.base import Paso


class PasoTests(Paso):
    titulo = "Tests y presupuesto"

    def construir(self) -> None:
        ttk.Label(
            self,
            text="Orden de tests (se ejecuta después de cada issue):",
        ).pack(anchor="w")
        fila = ttk.Frame(self)
        fila.pack(fill="x", pady=(2, 0))
        self.var_orden_tests = tk.StringVar(master=self, value=self.estado.test_command)
        ttk.Entry(fila, textvariable=self.var_orden_tests).pack(side="left", fill="x", expand=True)
        ttk.Button(fila, text="Detectar de nuevo", command=self.detectar).pack(side="left", padx=(8, 0))
        self.etiqueta_aviso = ttk.Label(self, text="", foreground="#b26a00", wraplength=700, justify="left")
        self.etiqueta_aviso.pack(anchor="w", pady=(2, 10))

        fila = ttk.Frame(self)
        fila.pack(fill="x", pady=(0, 10))
        ttk.Label(fila, text="Presupuesto máximo (dólares)").pack(side="left")
        self.var_presupuesto = tk.StringVar(master=self, value=str(self.estado.budget_usd))
        ttk.Entry(fila, textvariable=self.var_presupuesto, width=10).pack(side="left", padx=(8, 0))

        ttk.Label(self, text="Precios por millón de tokens:").pack(anchor="w")
        self.marco_precios = ttk.Frame(self)
        self.marco_precios.pack(fill="x", pady=(2, 0))
        self.vars_precios: dict[str, tuple[tk.StringVar, tk.StringVar]] = {}
        self._raiz_detectada = None

        self.var_orden_tests.trace_add("write", self._cambiado)
        self.var_presupuesto.trace_add("write", self._cambiado)

    def detectar(self) -> None:
        self.var_orden_tests.set(detectar_orden_tests(self.estado.raiz()))
        self._raiz_detectada = self.estado.raiz()

    def construir_precios(self) -> None:
        for hijo in self.marco_precios.winfo_children():
            hijo.destroy()
        self.vars_precios = {}
        for col, texto in enumerate(("Modelo", "Entrada ($/M)", "Salida ($/M)")):
            ttk.Label(self.marco_precios, text=texto, font=("Segoe UI", 9, "bold")).grid(
                row=0, column=col, sticky="w", padx=(0, 12)
            )
        for config in (self.estado.planner, self.estado.executor):
            modelo = (config.get("model") or "").strip()
            if config.get("provider") != "claude_cli" and modelo and modelo not in self.estado.precios:
                self.estado.precios[modelo] = [0.0, 0.0]
        fila = 1
        for modelo, (entrada, salida) in self.estado.precios.items():
            var_e = tk.StringVar(master=self, value=str(entrada))
            var_s = tk.StringVar(master=self, value=str(salida))
            ttk.Label(self.marco_precios, text=modelo).grid(row=fila, column=0, sticky="w", padx=(0, 12))
            ttk.Entry(self.marco_precios, textvariable=var_e, width=8).grid(row=fila, column=1, sticky="w")
            ttk.Entry(self.marco_precios, textvariable=var_s, width=8).grid(row=fila, column=2, sticky="w")
            var_e.trace_add("write", self._cambiado)
            var_s.trace_add("write", self._cambiado)
            self.vars_precios[modelo] = (var_e, var_s)
            fila += 1
        ttk.Label(
            self.marco_precios,
            text="Comprueba los precios en la web de cada proveedor; cambian a menudo.",
            foreground="#555555",
        ).grid(row=fila, column=0, columnspan=3, sticky="w", pady=(4, 0))

    def al_mostrar(self) -> None:
        if self._raiz_detectada != self.estado.raiz():
            self.detectar()
        self.construir_precios()
        self._cambiado()

    def _cambiado(self, *args) -> None:
        self.estado.test_command = self.var_orden_tests.get().strip()
        self.etiqueta_aviso.config(
            text="" if self.estado.test_command
            else "No hay orden de tests: el pipeline no podrá comprobar los cambios de la ejecutora."
        )
        p = leer_numero(self.var_presupuesto.get(), minimo_exclusivo=True)
        if p is not None:
            self.estado.budget_usd = p
        for modelo, (var_e, var_s) in self.vars_precios.items():
            a, b = leer_numero(var_e.get()), leer_numero(var_s.get())
            if a is not None and b is not None:
                self.estado.precios[modelo] = [a, b]
        self.notificar_cambio()

    def puede_avanzar(self) -> bool:
        if leer_numero(self.var_presupuesto.get(), minimo_exclusivo=True) is None:
            return False
        return all(
            leer_numero(e.get()) is not None and leer_numero(s.get()) is not None
            for e, s in self.vars_precios.values()
        )
