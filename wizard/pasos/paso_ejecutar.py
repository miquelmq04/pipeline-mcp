import queue
import tkinter as tk
from tkinter import messagebox, ttk

from wizard.logica.ejecucion import (
    ARCHIVOS_CONFIGURACION,
    Proceso,
    cambios_pendientes,
    commit_configuracion,
    extraer_run_id,
    leer_archivo_ejecucion,
    leer_presupuesto,
    listar_ejecuciones,
    orden_execute,
    orden_run,
)
from wizard.pasos.base import Paso


class PasoEjecutar(Paso):
    titulo = "Planificar y ejecutar"

    def construir(self) -> None:
        ttk.Label(self, text="¿Qué quieres que haga el pipeline? (una o dos frases)").pack(anchor="w")
        self.texto_peticion = tk.Text(self, height=3, wrap="word")
        self.texto_peticion.pack(fill="x", pady=(2, 4))
        ttk.Label(
            self,
            text=(
                "Planificar gasta tokens de la directora. Ejecutar gasta en la ejecutora, como máximo "
                "el presupuesto, y deja los cambios en una rama ia/<id> que luego revisas y fusionas tú."
            ),
            foreground="#555555", wraplength=740, justify="left",
        ).pack(anchor="w")

        fila_git = ttk.Frame(self)
        fila_git.pack(fill="x", pady=(6, 0))
        self.etiqueta_git = ttk.Label(fila_git, text="", wraplength=560, justify="left")
        self.etiqueta_git.pack(side="left")
        self.boton_commit = ttk.Button(fila_git, text="Commit de la configuración", command=self.hacer_commit)

        fila = ttk.Frame(self)
        fila.pack(fill="x", pady=(6, 0))
        ttk.Label(fila, text="Ejecución:").pack(side="left")
        self.var_ejecucion = tk.StringVar(master=self)
        self.combo_ejecuciones = ttk.Combobox(fila, textvariable=self.var_ejecucion, state="readonly")
        self.combo_ejecuciones.pack(side="left", fill="x", expand=True, padx=(8, 0))
        self.combo_ejecuciones.bind("<<ComboboxSelected>>", lambda _e: self._actualizar_botones())

        botones = ttk.Frame(self)
        botones.pack(fill="x", pady=6)
        self.boton_planificar = ttk.Button(botones, text="Planificar", command=self.planificar)
        self.boton_ejecutar = ttk.Button(botones, text="Ejecutar plan", command=self.ejecutar)
        self.boton_plan = ttk.Button(botones, text="Ver plan", command=lambda: self.ver("issues.md"))
        self.boton_informe = ttk.Button(botones, text="Ver informe", command=lambda: self.ver("report.md"))
        self.boton_cancelar = ttk.Button(botones, text="Cancelar", command=self.cancelar)
        for b in (self.boton_planificar, self.boton_ejecutar, self.boton_plan, self.boton_informe):
            b.pack(side="left", padx=(0, 6))
        self.boton_cancelar.pack(side="right")

        marco = ttk.Frame(self)
        marco.pack(fill="both", expand=True)
        self.texto_salida = tk.Text(marco, wrap="word", state="disabled", height=12)
        barra = ttk.Scrollbar(marco, command=self.texto_salida.yview)
        self.texto_salida.config(yscrollcommand=barra.set)
        barra.pack(side="right", fill="y")
        self.texto_salida.pack(side="left", fill="both", expand=True)

        self.ejecuciones = []
        self.pendientes: list[str] = []
        self.proceso: Proceso | None = None
        self._cola: queue.Queue = queue.Queue()
        self._accion = ""
        self._salida = ""

    # --- estado ---------------------------------------------------------

    @property
    def ocupado(self) -> bool:
        return self.proceso is not None

    def run_id_seleccionado(self) -> str | None:
        indice = self.combo_ejecuciones.current()
        return self.ejecuciones[indice].run_id if 0 <= indice < len(self.ejecuciones) else None

    def refrescar(self, seleccionar: str | None = None) -> None:
        raiz = self.estado.raiz()
        self.ejecuciones = listar_ejecuciones(raiz)
        self.combo_ejecuciones.config(values=[e.resumen for e in self.ejecuciones])
        ids = [e.run_id for e in self.ejecuciones]
        actual = seleccionar or self.run_id_seleccionado()
        if actual in ids:
            self.combo_ejecuciones.current(ids.index(actual))
        elif ids:
            self.combo_ejecuciones.current(0)
        else:
            self.var_ejecucion.set("")

        self.pendientes = cambios_pendientes(raiz) or []
        if not self.pendientes:
            self.etiqueta_git.config(text="✔ El repositorio no tiene cambios sin commit.", foreground="#1a7f37")
            self.boton_commit.pack_forget()
        else:
            config = [r for r in self.pendientes if r in ARCHIVOS_CONFIGURACION]
            otros = [r for r in self.pendientes if r not in ARCHIVOS_CONFIGURACION]
            texto = "✘ El pipeline necesita el repositorio sin cambios pendientes: " + ", ".join(self.pendientes[:6])
            if otros:
                texto += ". Haz commit tú de los archivos que no son de configuración."
            self.etiqueta_git.config(text=texto, foreground="#c62828")
            if config:
                self.boton_commit.pack(side="right")
            else:
                self.boton_commit.pack_forget()
        self._actualizar_botones()

    def _actualizar_botones(self) -> None:
        libre = not self.ocupado
        limpio = not self.pendientes
        hay_id = self.run_id_seleccionado() is not None
        raiz = self.estado.raiz()
        run_id = self.run_id_seleccionado()
        self.boton_planificar.state(["!disabled"] if libre and limpio else ["disabled"])
        self.boton_ejecutar.state(["!disabled"] if libre and hay_id else ["disabled"])
        hay_plan = hay_id and leer_archivo_ejecucion(raiz, run_id, "issues.md") is not None
        hay_informe = hay_id and leer_archivo_ejecucion(raiz, run_id, "report.md") is not None
        self.boton_plan.state(["!disabled"] if libre and hay_plan else ["disabled"])
        self.boton_informe.state(["!disabled"] if libre and hay_informe else ["disabled"])
        self.boton_commit.state(["!disabled"] if libre else ["disabled"])
        self.boton_cancelar.state(["!disabled"] if self.ocupado else ["disabled"])
        self.notificar_cambio()

    def al_mostrar(self) -> None:
        if not self.ocupado:
            self.refrescar()

    def puede_avanzar(self) -> bool:
        return not self.ocupado

    # --- acciones -------------------------------------------------------

    def hacer_commit(self) -> None:
        ok, mensaje = commit_configuracion(self.estado.raiz(), self.pendientes)
        self._poner_texto(mensaje)
        self.refrescar()

    def ver(self, nombre: str) -> None:
        run_id = self.run_id_seleccionado()
        texto = leer_archivo_ejecucion(self.estado.raiz(), run_id, nombre) if run_id else None
        self._poner_texto(texto or f"No hay {nombre} para esta ejecución.")

    def planificar(self) -> None:
        peticion = " ".join(self.texto_peticion.get("1.0", "end").split())
        if not peticion:
            self._poner_texto("Escribe primero qué quieres que haga el pipeline.")
            return
        if not self.estado.ruta_orquestador:
            self._poner_texto("Falta la ruta de orquestrador.py: ponla en el paso «Diagnóstico».")
            return
        self._lanzar("run", orden_run(self.estado.ruta_orquestador, self.estado.raiz(), peticion))

    def ejecutar(self, confirmar=None) -> None:
        run_id = self.run_id_seleccionado()
        if not run_id:
            return
        if not self.estado.ruta_orquestador:
            self._poner_texto("Falta la ruta de orquestrador.py: ponla en el paso «Diagnóstico».")
            return
        if confirmar is None:
            presupuesto = leer_presupuesto(self.estado.raiz())
            limite = f"hasta {presupuesto:g} $" if presupuesto is not None else "hasta el presupuesto"
            confirmar = lambda: messagebox.askyesno(  # noqa: E731
                "Ejecutar plan",
                f"La ejecutora implementará el plan {run_id} y gastará {limite}. "
                f"Los cambios quedarán en la rama ia/{run_id}. ¿Continuar?",
                parent=self,
            )
        if not confirmar():
            return
        self._lanzar("execute", orden_execute(self.estado.ruta_orquestador, self.estado.raiz(), run_id))

    def cancelar(self) -> None:
        if self.proceso:
            self.proceso.cancelar()

    # --- proceso en vivo -------------------------------------------------

    def _lanzar(self, accion: str, orden: list[str]) -> None:
        self._accion = accion
        self._salida = ""
        self._poner_texto("")
        self.proceso = Proceso(
            orden, self.estado.raiz(),
            al_linea=lambda l: self._cola.put(("linea", l)),
            al_terminar=lambda c: self._cola.put(("fin", c)),
        )
        self._actualizar_botones()
        self.after(100, self._vaciar_cola)

    def _vaciar_cola(self) -> None:
        terminado, codigo = False, None
        try:
            while True:
                tipo, valor = self._cola.get_nowait()
                if tipo == "linea":
                    self._salida += valor + "\n"
                    self._anadir_texto(valor + "\n")
                else:
                    terminado, codigo = True, valor
        except queue.Empty:
            pass
        if terminado:
            self._terminado(codigo)
        else:
            self.after(100, self._vaciar_cola)

    def _terminado(self, codigo) -> None:
        self.proceso = None
        nuevo = extraer_run_id(self._salida) if self._accion == "run" else None
        if codigo == 0 and self._accion == "run" and nuevo:
            self._anadir_texto(f"\n✔ Plan {nuevo} listo. Revísalo arriba y pulsa «Ejecutar plan» si te convence.\n")
        elif codigo == 0 and self._accion == "execute":
            self._anadir_texto("\n✔ Ejecución terminada. Pulsa «Ver informe» para ver el resultado y el coste.\n")
        else:
            self._anadir_texto(f"\n✘ El proceso ha terminado con código {codigo}.\n")
        self.refrescar(seleccionar=nuevo)

    # --- texto -------------------------------------------------------------

    def _poner_texto(self, t: str) -> None:
        self.texto_salida.config(state="normal")
        self.texto_salida.delete("1.0", "end")
        self.texto_salida.insert("1.0", t)
        self.texto_salida.config(state="disabled")

    def _anadir_texto(self, t: str) -> None:
        self.texto_salida.config(state="normal")
        self.texto_salida.insert("end", t)
        self.texto_salida.see("end")
        self.texto_salida.config(state="disabled")
