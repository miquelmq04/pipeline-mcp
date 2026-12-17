import queue
import threading
import tkinter as tk
from tkinter import filedialog, ttk

from wizard.logica.diagnostico import cargar_ajustes, ejecutar_doctor, guardar_ajustes
from wizard.pasos.base import Paso


class PasoDiagnostico(Paso):
    titulo = "Diagnóstico"

    def construir(self) -> None:
        ruta_inicial = self.estado.ruta_orquestador or str(cargar_ajustes().get("ruta_orquestador", ""))
        ttk.Label(self, text="Ruta de orquestrador.py:").pack(anchor="w")
        fila = ttk.Frame(self)
        fila.pack(fill="x", pady=(2, 8))
        self.var_ruta_orquestador = tk.StringVar(master=self, value=ruta_inicial)
        self.estado.ruta_orquestador = ruta_inicial
        self.var_ruta_orquestador.trace_add(
            "write", lambda *_: setattr(self.estado, "ruta_orquestador", self.var_ruta_orquestador.get().strip())
        )
        ttk.Entry(fila, textvariable=self.var_ruta_orquestador).pack(side="left", fill="x", expand=True)
        ttk.Button(fila, text="Examinar…", command=self.examinar).pack(side="left", padx=(8, 0))

        self.boton_ejecutar = ttk.Button(self, text="Ejecutar diagnóstico", command=self.ejecutar)
        self.boton_ejecutar.pack(anchor="w")
        self.texto_salida = tk.Text(self, height=14, wrap="word", state="disabled")
        self.texto_salida.pack(fill="both", expand=True, pady=(8, 0))
        self._cola: queue.Queue = queue.Queue()
        self.ejecutando = False

    def examinar(self) -> None:
        ruta = filedialog.askopenfilename(
            parent=self, title="Elige orquestrador.py",
            filetypes=[("Python", "*.py"), ("Todos", "*.*")],
        )
        if ruta:
            self.var_ruta_orquestador.set(ruta)

    def ejecutar(self) -> None:
        ruta = self.var_ruta_orquestador.get().strip()
        self.estado.ruta_orquestador = ruta
        try:
            guardar_ajustes({**cargar_ajustes(), "ruta_orquestador": ruta})
        except OSError:
            pass
        self.ejecutando = True
        self.boton_ejecutar.state(["disabled"])
        self._poner_texto("Ejecutando el diagnóstico…")
        self.notificar_cambio()
        threading.Thread(target=self._trabajo, args=(ruta, self.estado.raiz()), daemon=True).start()
        self.after(100, self._comprobar)

    def _trabajo(self, ruta: str, raiz: str) -> None:
        # Corre en el hilo secundario: no toca tkinter.
        self._cola.put(ejecutar_doctor(ruta, raiz))

    def _comprobar(self) -> None:
        try:
            codigo, texto = self._cola.get_nowait()
        except queue.Empty:
            self.after(100, self._comprobar)
            return
        self.mostrar_salida(codigo, texto)

    def mostrar_salida(self, codigo, texto: str) -> None:
        self.ejecutando = False
        self.boton_ejecutar.state(["!disabled"])
        pie = "" if codigo is None else f"\n\nCódigo de salida: {codigo}"
        self._poner_texto(texto + pie)
        self.notificar_cambio()

    def _poner_texto(self, t: str) -> None:
        self.texto_salida.config(state="normal")
        self.texto_salida.delete("1.0", "end")
        self.texto_salida.insert("1.0", t)
        self.texto_salida.config(state="disabled")

    def puede_avanzar(self) -> bool:
        return not self.ejecutando
