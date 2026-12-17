from pipeline_mcp.mcp import tools_repo, tools_keys, tools_runs
from pipeline_mcp.mcp.protocol import Herramienta

NOMBRES = (
    "comprobar_requisitos",
    "crear_commit_inicial",
    "comprobar_sesion_claude",
    "detectar_tests",
    "escribir_configuracion",
    "estado_claves",
    "preparar_env",
    "pedir_clave",
    "diagnostico",
    "planificar",
    "ejecutar",
    "estado_proceso",
    "listar_ejecuciones",
    "leer_plan",
    "leer_informe",
)


def todas() -> list[Herramienta]:
    lista = [
        *tools_repo.HERRAMIENTAS,
        *tools_keys.HERRAMIENTAS,
        *tools_runs.HERRAMIENTAS,
    ]
    nombres = [h.nombre for h in lista]
    if len(set(nombres)) != len(nombres):
        raise RuntimeError("Hay herramientas con el nombre repetido.")
    return lista
