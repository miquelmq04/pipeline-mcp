import sys

from pipeline_mcp.mcp.herramientas import todas
from pipeline_mcp.mcp.protocolo import servir


def main() -> None:
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    servir(sys.stdin, sys.stdout, todas())


if __name__ == "__main__":
    main()
