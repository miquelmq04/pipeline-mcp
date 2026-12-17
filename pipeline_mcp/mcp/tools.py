from pipeline_mcp.mcp import tools_repo, tools_keys, tools_runs
from pipeline_mcp.mcp.protocol import Tool

NOMBRES = (
    "check_requirements",
    "create_initial_commit",
    "check_claude_session",
    "detect_tests",
    "write_config",
    "keys_status",
    "prepare_env",
    "request_key",
    "diagnostico",
    "planificar",
    "ejecutar",
    "estado_proceso",
    "listar_ejecuciones",
    "leer_plan",
    "leer_informe",
)


def todas() -> list[Tool]:
    lista = [
        *tools_repo.TOOLS,
        *tools_keys.TOOLS,
        *tools_runs.HERRAMIENTAS,
    ]
    nombres = [h.name for h in lista]
    if len(set(nombres)) != len(nombres):
        raise RuntimeError("Hay herramientas con el nombre repetido.")
    return lista
