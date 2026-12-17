import argparse
import os
import sys

from pipeline_mcp import __version__
from pipeline_mcp.mcp.comun import VARIABLE_ORQUESTRADOR
from pipeline_mcp.mcp.herramientas import todas
from pipeline_mcp.mcp.protocolo import servir

DESCRIPCION = (
    "Servidor MCP del pipeline directora + ejecutora. Ofrece a tu agente "
    "(Claude Code, Codex, Cursor…) las herramientas para configurar y ejecutar "
    "orquestrador.py en cualquier repositorio. No se usa a mano: lo lanza el "
    "agente MCP, que habla con él por stdin/stdout."
)

EPILOGO = (
    "La ruta de orquestrador.py se toma de la opción --orquestrador, de la "
    "variable de entorno PIPELINE_ORQUESTRADOR o de «ruta_orquestador» en "
    "~/.pipeline-wizard.json.\n\n"
    "Ejemplo de registro:\n"
    "  claude mcp add pipeline -s user "
    "-e PIPELINE_ORQUESTRADOR=/ruta/a/orquestrador.py -- pipeline-mcp"
)


def crear_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pipeline-mcp",
        description=DESCRIPCION,
        epilog=EPILOGO,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"pipeline-mcp {__version__}",
        help="Muestra la versión y termina.",
    )
    parser.add_argument(
        "--orquestrador",
        metavar="RUTA",
        help="Ruta de orquestrador.py; fija PIPELINE_ORQUESTRADOR para este servidor.",
    )
    return parser


def _reconfigurar(flujo, **opciones) -> None:
    if hasattr(flujo, "reconfigure"):
        flujo.reconfigure(**opciones)


def main(argv: list[str] | None = None) -> None:
    argumentos = crear_parser().parse_args(argv)
    if argumentos.orquestrador:
        os.environ[VARIABLE_ORQUESTRADOR] = argumentos.orquestrador
    _reconfigurar(sys.stdin, encoding="utf-8")
    _reconfigurar(sys.stdout, encoding="utf-8", newline="\n")
    _reconfigurar(sys.stderr, encoding="utf-8", errors="replace")
    servir(sys.stdin, sys.stdout, todas())


if __name__ == "__main__":
    main()
