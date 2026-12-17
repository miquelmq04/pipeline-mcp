"""Protocolo JSON-RPC 2.0 por stdio para el servidor MCP del pipeline."""

import json
import sys
from dataclasses import dataclass, field
from typing import Callable, TextIO

from pipeline_mcp import __version__

VERSION_PROTOCOLO = "2025-06-18"
NOMBRE_SERVIDOR = "pipeline"
VERSION_SERVIDOR = __version__


class ErrorHerramienta(Exception):
    """Error previsto de una herramienta; el mensaje se devuelve tal cual al agente."""


@dataclass(frozen=True)
class Herramienta:
    nombre: str
    descripcion: str
    esquema: dict
    funcion: Callable[[dict], dict]


def _respuesta(id_, resultado: dict) -> dict:
    return {"jsonrpc": "2.0", "id": id_, "result": resultado}


def _error(id_, codigo: int, mensaje: str) -> dict:
    return {"jsonrpc": "2.0", "id": id_, "error": {"code": codigo, "message": mensaje}}


def _resultado_herramienta(texto: str, es_error: bool = False) -> dict:
    resultado = {"content": [{"type": "text", "text": texto}]}
    if es_error:
        resultado["isError"] = True
    return resultado


def llamar_herramienta(params: dict, herramientas: list[Herramienta]) -> dict:
    nombre = params.get("name")
    if not isinstance(nombre, str) or not nombre:
        return _resultado_herramienta("Falta el nombre de la herramienta.", True)

    herramienta = next((h for h in herramientas if h.nombre == nombre), None)
    if herramienta is None:
        return _resultado_herramienta(f"Herramienta desconocida: {nombre}", True)

    argumentos = params.get("arguments") or {}
    if not isinstance(argumentos, dict):
        return _resultado_herramienta("Los argumentos deben ser un objeto JSON.", True)

    faltan = [
        requerido
        for requerido in herramienta.esquema.get("required", [])
        if argumentos.get(requerido) is None
    ]
    if faltan:
        return _resultado_herramienta("Faltan argumentos: " + ", ".join(faltan), True)

    try:
        resultado = herramienta.funcion(argumentos)
    except ErrorHerramienta as e:
        return _resultado_herramienta(str(e), True)
    except Exception as e:
        print(f"Error en {nombre}: {type(e).__name__}: {e}", file=sys.stderr)
        return _resultado_herramienta(f"Error inesperado en {nombre}: {e}", True)

    return _resultado_herramienta(json.dumps(resultado, ensure_ascii=False))


def procesar(mensaje, herramientas: list[Herramienta]) -> dict | None:
    if isinstance(mensaje, str):
        try:
            mensaje = json.loads(mensaje)
        except ValueError:
            return _error(None, -32700, "JSON no válido.")

    if not isinstance(mensaje, dict) or not isinstance(mensaje.get("method"), str):
        if isinstance(mensaje, dict) and "id" not in mensaje:
            return None
        id_ = mensaje.get("id") if isinstance(mensaje, dict) else None
        return _error(id_, -32600, "Petición no válida.")

    if "id" not in mensaje:
        return None

    id_ = mensaje.get("id")
    metodo = mensaje["method"]
    params = mensaje.get("params") or {}
    if not isinstance(params, dict):
        params = {}

    if metodo == "initialize":
        return _respuesta(
            id_,
            {
                "protocolVersion": params.get("protocolVersion") or VERSION_PROTOCOLO,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": NOMBRE_SERVIDOR, "version": VERSION_SERVIDOR},
            },
        )
    if metodo == "ping":
        return _respuesta(id_, {})
    if metodo == "tools/list":
        return _respuesta(
            id_,
            {
                "tools": [
                    {
                        "name": h.nombre,
                        "description": h.descripcion,
                        "inputSchema": h.esquema,
                    }
                    for h in herramientas
                ]
            },
        )
    if metodo == "tools/call":
        return _respuesta(id_, llamar_herramienta(params, herramientas))
    return _error(id_, -32601, f"Método desconocido: {metodo}")


def servir(entrada: TextIO, salida: TextIO, herramientas: list[Herramienta]) -> None:
    for linea in entrada:
        linea = linea.strip()
        if not linea:
            continue
        respuesta = procesar(linea, herramientas)
        if respuesta is not None:
            salida.write(json.dumps(respuesta, ensure_ascii=False) + "\n")
            salida.flush()
