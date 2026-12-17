import os
import re
import subprocess
import sys
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from pipeline_mcp.logica import ejecucion
from pipeline_mcp.logica.diagnostico import ejecutar_doctor
from pipeline_mcp.mcp.comun import (
    PROPIEDAD_ORQUESTRADOR,
    PROPIEDAD_REPO,
    esquema,
    resolver_orquestrador,
    ruta_repo,
)
from pipeline_mcp.mcp.protocolo import ErrorHerramienta, Herramienta

_RE_RUN_ID = re.compile(r"^[0-9A-Za-z_-]+$")


def _run_id(argumentos: dict) -> str:
    valor = argumentos.get("run_id")
    if not isinstance(valor, str) or not _RE_RUN_ID.fullmatch(valor):
        raise ErrorHerramienta("run_id no válido.")
    return valor


@dataclass
class ProcesoLanzado:
    id: str
    tipo: str
    popen: subprocess.Popen
    registro: Path
    run_id: str | None


_PROCESOS: dict[str, ProcesoLanzado] = {}
_CANDADO = threading.Lock()


def lanzar(
    orden: list[str],
    repo: str,
    tipo: str,
    run_id: str | None = None,
) -> ProcesoLanzado:
    id_ = f"{tipo}-{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"
    carpeta = Path(repo) / ".pipeline" / "_procesos"
    registro = carpeta / f"{id_}.log"
    opciones = (
        {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}
        if sys.platform.startswith("win")
        else {}
    )

    try:
        carpeta.mkdir(parents=True, exist_ok=True)
        with open(registro, "w", encoding="utf-8") as salida:
            popen = subprocess.Popen(
                orden,
                cwd=repo,
                stdin=subprocess.DEVNULL,
                stdout=salida,
                stderr=subprocess.STDOUT,
                env=dict(
                    os.environ,
                    PYTHONUTF8="1",
                    PYTHONIOENCODING="utf-8",
                ),
                **opciones,
            )
    except OSError as e:
        raise ErrorHerramienta(f"No se ha podido lanzar el proceso: {e}") from e

    proceso = ProcesoLanzado(
        id=id_,
        tipo=tipo,
        popen=popen,
        registro=registro,
        run_id=run_id,
    )
    with _CANDADO:
        _PROCESOS[id_] = proceso
    return proceso


def herramienta_planificar(argumentos: dict) -> dict:
    repo = ruta_repo(argumentos)
    peticion = str(argumentos.get("peticion", "")).strip()
    if not peticion:
        raise ErrorHerramienta("La petición está vacía.")
    orquestrador = resolver_orquestrador(argumentos)
    proceso = lanzar(
        ejecucion.orden_run(orquestrador, repo, peticion),
        repo,
        "planificar",
    )
    return {
        "proceso": proceso.id,
        "registro": str(proceso.registro),
        "mensaje": (
            "Planificación lanzada en segundo plano. "
            "Consulta estado_proceso hasta que termine."
        ),
    }


def herramienta_ejecutar(argumentos: dict) -> dict:
    repo = ruta_repo(argumentos)
    run_id = _run_id(argumentos)
    if not (Path(repo) / ".pipeline" / run_id / "state.json").exists():
        raise ErrorHerramienta(
            f"No existe la ejecución {run_id} en este repositorio."
        )
    orquestrador = resolver_orquestrador(argumentos)
    proceso = lanzar(
        ejecucion.orden_execute(orquestrador, repo, run_id),
        repo,
        "ejecutar",
        run_id,
    )
    return {
        "proceso": proceso.id,
        "registro": str(proceso.registro),
        "mensaje": (
            "Ejecución lanzada en segundo plano. "
            "Consulta estado_proceso hasta que termine."
        ),
    }


def herramienta_estado_proceso(argumentos: dict) -> dict:
    id_ = str(argumentos["proceso"])
    with _CANDADO:
        proceso = _PROCESOS.get(id_)
    if proceso is None:
        raise ErrorHerramienta(
            f"No hay ningún proceso con id {id_}. Los procesos se pierden si "
            "el servidor se reinicia; consulta listar_ejecuciones."
        )

    n = argumentos.get("lineas", 40)
    if not isinstance(n, int) or isinstance(n, bool):
        n = 40
    n = max(1, min(500, n))

    codigo = proceso.popen.poll()
    try:
        texto = proceso.registro.read_text(encoding="utf-8", errors="replace")
    except OSError:
        texto = ""

    run_id = ejecucion.extraer_run_id(texto) or proceso.run_id
    return {
        "proceso": proceso.id,
        "tipo": proceso.tipo,
        "terminado": codigo is not None,
        "codigo_salida": codigo,
        "run_id": run_id,
        "ultimas_lineas": texto.splitlines()[-n:],
    }


def herramienta_diagnostico(argumentos: dict) -> dict:
    repo = ruta_repo(argumentos)
    orquestrador = resolver_orquestrador(argumentos)
    codigo, texto = ejecutar_doctor(orquestrador, repo)
    if codigo is None:
        raise ErrorHerramienta(texto)
    return {
        "codigo_salida": codigo,
        "correcto": codigo == 0,
        "salida": texto,
    }


def herramienta_listar_ejecuciones(argumentos: dict) -> dict:
    repo = ruta_repo(argumentos)
    return {
        "ejecuciones": [
            {
                "run_id": e.run_id,
                "peticion": e.peticion,
                "rama": e.rama,
                "total": e.total,
                "hechas": e.hechas,
                "fallidas": e.fallidas,
                "pendientes": e.pendientes,
                "resumen": e.resumen,
            }
            for e in ejecucion.listar_ejecuciones(repo)
        ]
    }


def herramienta_leer_plan(argumentos: dict) -> dict:
    repo = ruta_repo(argumentos)
    run_id = _run_id(argumentos)
    texto = ejecucion.leer_archivo_ejecucion(repo, run_id, "issues.md")
    if texto is None:
        raise ErrorHerramienta(
            f"La ejecución {run_id} no tiene plan (issues.md)."
        )
    return {"run_id": run_id, "plan": texto}


def herramienta_leer_informe(argumentos: dict) -> dict:
    repo = ruta_repo(argumentos)
    run_id = _run_id(argumentos)
    texto = ejecucion.leer_archivo_ejecucion(repo, run_id, "report.md")
    if texto is None:
        raise ErrorHerramienta(
            f"La ejecución {run_id} todavía no tiene informe (report.md): "
            "quizá aún no se ha ejecutado o no ha terminado."
        )
    return {"run_id": run_id, "informe": texto}


_PROPIEDAD_PETICION = {
    "type": "string",
    "description": "Petición o encargo que se quiere planificar.",
}
_PROPIEDAD_RUN_ID = {
    "type": "string",
    "description": "Identificador de la ejecución, por ejemplo 20261231-120000.",
}
_PROPIEDAD_PROCESO = {
    "type": "string",
    "description": "Identificador del proceso devuelto por planificar o ejecutar.",
}
_PROPIEDAD_LINEAS = {
    "type": "integer",
    "description": "Número de últimas líneas del registro que se quieren devolver (1 a 500).",
}


def _crear_herramienta(
    nombre: str,
    descripcion: str,
    esquema_entrada: dict,
    funcion,
) -> Herramienta:
    equivalencias = {
        "nombre": nombre,
        "name": nombre,
        "descripcion": descripcion,
        "description": descripcion,
        "esquema": esquema_entrada,
        "schema": esquema_entrada,
        "esquema_entrada": esquema_entrada,
        "input_schema": esquema_entrada,
        "inputSchema": esquema_entrada,
        "parametros": esquema_entrada,
        "funcion": funcion,
        "manejador": funcion,
        "handler": funcion,
        "ejecutar": funcion,
        "llamada": funcion,
    }
    campos = getattr(Herramienta, "__dataclass_fields__", None) or getattr(
        Herramienta, "_fields", None
    )
    if campos:
        kwargs = {
            campo: equivalencias[campo]
            for campo in campos
            if campo in equivalencias
        }
        try:
            return Herramienta(**kwargs)
        except TypeError:
            pass
    try:
        return Herramienta(
            nombre=nombre,
            descripcion=descripcion,
            esquema=esquema_entrada,
            funcion=funcion,
        )
    except TypeError:
        return Herramienta(nombre, descripcion, esquema_entrada, funcion)


HERRAMIENTAS = [
    _crear_herramienta(
        "diagnostico",
        (
            "Comprueba que el repositorio y el orquestrador estén listos para "
            "trabajar. Devuelve el código de salida y la salida del diagnóstico."
        ),
        esquema(
            {
                "repo": PROPIEDAD_REPO,
                "orquestrador": PROPIEDAD_ORQUESTRADOR,
            },
            ["repo"],
        ),
        herramienta_diagnostico,
    ),
    _crear_herramienta(
        "planificar",
        (
            "Crea únicamente el plan de trabajo (--plan-only) para una petición, "
            "sin ejecutar cambios. Devuelve enseguida un id de proceso; hay que "
            "llamar a estado_proceso repetidamente hasta que terminado sea true "
            "para obtener el run_id y después enseñar el plan con leer_plan antes "
            "de ejecutar."
        ),
        esquema(
            {
                "repo": PROPIEDAD_REPO,
                "peticion": _PROPIEDAD_PETICION,
                "orquestrador": PROPIEDAD_ORQUESTRADOR,
            },
            ["repo", "peticion"],
        ),
        herramienta_planificar,
    ),
    _crear_herramienta(
        "ejecutar",
        (
            "Ejecuta en segundo plano un plan ya aprobado por la persona. Solo "
            "debe llamarse cuando la persona ha aprobado el plan; devuelve un id "
            "de proceso que hay que consultar con estado_proceso."
        ),
        esquema(
            {
                "repo": PROPIEDAD_REPO,
                "run_id": _PROPIEDAD_RUN_ID,
                "orquestrador": PROPIEDAD_ORQUESTRADOR,
            },
            ["repo", "run_id"],
        ),
        herramienta_ejecutar,
    ),
    _crear_herramienta(
        "estado_proceso",
        (
            "Consulta el estado de un proceso lanzado con planificar o ejecutar: "
            "si ha terminado, su código de salida, el run_id detectado y las "
            "últimas líneas de su registro."
        ),
        esquema(
            {
                "proceso": _PROPIEDAD_PROCESO,
                "lineas": _PROPIEDAD_LINEAS,
            },
            ["proceso"],
        ),
        herramienta_estado_proceso,
    ),
    _crear_herramienta(
        "listar_ejecuciones",
        (
            "Lista las ejecuciones existentes en el repositorio, con su run_id, "
            "petición, rama, progreso y resumen."
        ),
        esquema({"repo": PROPIEDAD_REPO}, ["repo"]),
        herramienta_listar_ejecuciones,
    ),
    _crear_herramienta(
        "leer_plan",
        (
            "Devuelve el contenido del plan (issues.md) de una ejecución ya "
            "planificada."
        ),
        esquema(
            {
                "repo": PROPIEDAD_REPO,
                "run_id": _PROPIEDAD_RUN_ID,
            },
            ["repo", "run_id"],
        ),
        herramienta_leer_plan,
    ),
    _crear_herramienta(
        "leer_informe",
        (
            "Devuelve el informe (report.md) de una ejecución ya terminada."
        ),
        esquema(
            {
                "repo": PROPIEDAD_REPO,
                "run_id": _PROPIEDAD_RUN_ID,
            },
            ["repo", "run_id"],
        ),
        herramienta_leer_informe,
    ),
]
