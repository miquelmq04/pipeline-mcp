from pipeline_mcp.mcp import herramientas_repo, herramientas_claves, herramientas_procesos
from pipeline_mcp.mcp.protocolo import Herramienta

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
        *herramientas_repo.HERRAMIENTAS,
        *herramientas_claves.HERRAMIENTAS,
        *herramientas_procesos.HERRAMIENTAS,
    ]
    nombres = [h.nombre for h in lista]
    if len(set(nombres)) != len(nombres):
        raise RuntimeError("Hay herramientas con el nombre repetido.")
    return lista
