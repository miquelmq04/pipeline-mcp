import json
import shutil
import subprocess
from pathlib import Path

from pipeline_mcp.logica import configuracion, modelos, requisitos
from pipeline_mcp.mcp.comun import PROPIEDAD_REPO, esquema, ruta_repo
from pipeline_mcp.mcp.protocolo import ErrorHerramienta, Herramienta


def herramienta_comprobar_requisitos(argumentos: dict) -> dict:
    repo = str(argumentos["repo"])
    comprobaciones = requisitos.comprobar_requisitos(repo)
    correcto = requisitos.todo_correcto(comprobaciones)
    return {
        "todo_correcto": correcto,
        "raiz": requisitos.obtener_raiz_repo(repo) if correcto else "",
        "comprobaciones": [
            {"nombre": x.nombre, "ok": x.ok, "detalle": x.detalle}
            for x in comprobaciones
        ],
    }


def herramienta_crear_commit_inicial(argumentos: dict) -> dict:
    repo = ruta_repo(argumentos)
    comprobacion_git = requisitos.comprobar_repo_git(repo)
    if not comprobacion_git.ok:
        raise ErrorHerramienta(comprobacion_git.detalle)
    if requisitos.comprobar_primer_commit(repo).ok:
        return {"creado": False, "mensaje": "El repositorio ya tiene commits."}
    ok, mensaje = requisitos.crear_commit_inicial(repo)
    if not ok:
        raise ErrorHerramienta(mensaje)
    return {"creado": True, "mensaje": mensaje}


def herramienta_comprobar_sesion_claude(argumentos: dict) -> dict:
    ruta = shutil.which("claude")
    if ruta is None:
        return {"instalado": False, "sesion_iniciada": False, "metodo": None}
    try:
        resultado = subprocess.run(
            [ruta, "auth", "status"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired:
        raise ErrorHerramienta("«claude auth status» no ha respondido a tiempo.")
    except (FileNotFoundError, OSError):
        return {"instalado": False, "sesion_iniciada": False, "metodo": None}
    try:
        datos = json.loads(resultado.stdout)
    except (TypeError, ValueError):
        datos = None
    if not isinstance(datos, dict):
        return {"instalado": True, "sesion_iniciada": False, "metodo": None}
    sesion = datos.get("loggedIn") is True
    metodo = datos.get("authMethod") if sesion else None
    if not isinstance(metodo, str):
        metodo = None
    return {"instalado": True, "sesion_iniciada": sesion, "metodo": metodo}


def herramienta_detectar_tests(argumentos: dict) -> dict:
    repo = ruta_repo(argumentos)
    orden = configuracion.detectar_orden_tests(repo)
    return {"test_command": orden, "encontrado": bool(orden)}


def herramienta_escribir_configuracion(argumentos: dict) -> dict:
    repo = ruta_repo(argumentos)
    planner = argumentos["planner"]
    executor = argumentos["executor"]
    if not isinstance(planner, dict) or not isinstance(executor, dict):
        raise ErrorHerramienta("planner y executor deben ser objetos.")
    for nombre, cfg in (("planner", planner), ("executor", executor)):
        errores = modelos.validar_config(cfg)
        if errores:
            raise ErrorHerramienta(nombre + ": " + " ".join(errores))
    test_command = str(argumentos.get("test_command") or "")
    budget = configuracion.leer_numero(
        str(argumentos.get("budget_usd", 3.0)), minimo_exclusivo=True
    )
    if budget is None:
        raise ErrorHerramienta("budget_usd debe ser un número mayor que 0.")
    precios = argumentos.get("precios") or configuracion.precios_por_defecto()
    context_files = argumentos.get("context_files")
    sobrescribir = argumentos.get("sobrescribir") is True
    try:
        datos = configuracion.generar_pipeline(
            test_command, planner, executor, precios, budget, context_files
        )
    except (TypeError, ValueError, AttributeError):
        raise ErrorHerramienta(
            "precios no válidos: deben ser {modelo: [entrada, salida]} en dólares por millón de tokens."
        )
    nombre = str(argumentos.get("nombre_proyecto") or Path(repo).name)
    try:
        escritos = configuracion.escribir_archivos(
            repo,
            configuracion.pipeline_a_texto(datos),
            configuracion.plantilla_claude_md(nombre, test_command),
            sobrescribir,
        )
    except FileExistsError:
        raise ErrorHerramienta(
            "Ya existe pipeline.json. Vuelve a llamar con sobrescribir: true solo si la persona quiere reemplazarlo."
        )
    return {
        "escritos": [Path(e).name for e in escritos],
        "variables_necesarias": modelos.variables_necesarias(planner, executor),
        "usa_suscripcion": modelos.usa_suscripcion(planner, executor),
    }


HERRAMIENTAS: list[Herramienta] = [
    Herramienta(
        "comprobar_requisitos",
        "Comprueba los requisitos del repositorio (que la carpeta exista, que sea un repositorio git y que tenga commit inicial). Úsala antes de configurar el pipeline o cuando necesites saber qué falta. Devuelve todo_correcto, la raíz del repositorio si todo está correcto y la lista de comprobaciones con nombre, ok y detalle.",
        esquema({"repo": PROPIEDAD_REPO}, ["repo"]),
        herramienta_comprobar_requisitos,
    ),
    Herramienta(
        "crear_commit_inicial",
        "Crea el commit inicial en un repositorio git que todavía no tiene commits. Úsala cuando comprobar_requisitos indique que falta el primer commit; si el repositorio ya tiene commits no hace nada. Devuelve creado (true si se ha creado el commit) y un mensaje.",
        esquema({"repo": PROPIEDAD_REPO}, ["repo"]),
        herramienta_crear_commit_inicial,
    ),
    Herramienta(
        "comprobar_sesion_claude",
        "Comprueba si la CLI de Claude está instalada y si hay una sesión iniciada. Úsala para saber si un provider claude_cli puede funcionar con suscripción. Devuelve instalado, sesion_iniciada y metodo (por ejemplo claude.ai), sin datos personales.",
        esquema({}),
        herramienta_comprobar_sesion_claude,
    ),
    Herramienta(
        "detectar_tests",
        "Detecta el comando de tests del repositorio (pytest, npm test, etc.). Úsala para elegir test_command antes de escribir la configuración. Devuelve test_command (cadena vacía si no se detecta) y encontrado.",
        esquema({"repo": PROPIEDAD_REPO}, ["repo"]),
        herramienta_detectar_tests,
    ),
    Herramienta(
        "escribir_configuracion",
        "Crea pipeline.json con la configuración del pipeline y crea CLAUDE.md solo si no existe. No sobrescribe pipeline.json salvo que se pase sobrescribir: true. Para Anthropic por API se usa key_env PIPELINE_ANTHROPIC_KEY. Úsala cuando ya tengas un planner y un executor válidos. Devuelve los archivos escritos, las variables de clave necesarias (variables_necesarias) y si se usa suscripción (usa_suscripcion).",
        esquema(
            {
                "repo": PROPIEDAD_REPO,
                "test_command": {
                    "type": "string",
                    "description": "Comando para ejecutar los tests del proyecto (por ejemplo pytest). Si se omite, se deja vacío.",
                },
                "planner": {
                    "type": "object",
                    "description": "Configuración del planner: provider, model y, según el proveedor, base_url, key_env o command.",
                },
                "executor": {
                    "type": "object",
                    "description": "Configuración del executor: provider, model y, según el proveedor, base_url, key_env o command.",
                },
                "budget_usd": {
                    "type": "number",
                    "description": "Presupuesto máximo en dólares para cada ejecución; debe ser mayor que 0. Por defecto 3.0.",
                },
                "precios": {
                    "type": "object",
                    "description": "Precios por modelo en dólares por millón de tokens con forma {modelo: [entrada, salida]}.",
                },
                "context_files": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Lista de rutas de archivos de contexto que se incluirán en el pipeline.",
                },
                "nombre_proyecto": {
                    "type": "string",
                    "description": "Nombre del proyecto para CLAUDE.md; por defecto el nombre de la carpeta del repositorio.",
                },
                "sobrescribir": {
                    "type": "boolean",
                    "description": "Si es true, reemplaza pipeline.json si ya existe. CLAUDE.md nunca se sobrescribe.",
                },
            },
            ["repo", "planner", "executor"],
        ),
        herramienta_escribir_configuracion,
    ),
]
