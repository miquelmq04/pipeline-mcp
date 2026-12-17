# Prueba appDevIA: herramientas MCP del pipeline

## Qué hace
Un servidor MCP (Model Context Protocol) con las herramientas que usa el agente de cada
persona (Claude Code, Codex, Cursor…) para configurar y ejecutar el pipeline director +
ejecutor (`orquestrador.py` de la skill pipeline-setup) en cualquier repositorio. El agente
hace de intermediario entre la persona y el sistema: decide qué hacer y llama a estas
herramientas, que lo hacen de forma determinista y comprobada. No hay interfaz gráfica.

## Estructura
- `pipeline_mcp/__init__.py`: define `__version__`, la única fuente de la versión (la usa `protocolo.py`).
- `pipeline_mcp/logica/`: lógica sin interfaz y con tests (requisitos, modelos, configuración,
  entorno y claves, diagnóstico, ejecución). Es la base de las herramientas.
- `pipeline_mcp/mcp/`: el servidor MCP.
  - `protocolo.py`: JSON-RPC 2.0 por stdio, sin dependencias.
  - `herramientas.py`: registro de herramientas (nombre, descripción, inputSchema, función).
  - `__main__.py`: punto de entrada, `py -m pipeline_mcp.mcp` o la orden `pipeline-mcp` una vez instalado; acepta `--version`, `--help` y `--orquestrador RUTA` (fija `PIPELINE_ORQUESTRADOR`).
- `tests/`: tests con unittest (`test_*.py`). `tests/orquestrador_falso.py` imita al
  orquestador real para probar sin gastar tokens.
- `pipeline.json`: configuración del pipeline de este propio repositorio.
- `pyproject.toml`: empaquetado con setuptools, sin dependencias; define la orden `pipeline-mcp` (`pipeline_mcp.mcp.__main__:main`) y solo empaqueta `pipeline_mcp*`, no `tests/`. La versión debe coincidir con `pipeline_mcp.__version__`.
- `README.md`: instrucciones para personas de fuera (instalación con pipx/pip, registro en Claude Code, Codex y Cursor, y uso).

## Protocolo MCP (transporte stdio)
- Un mensaje JSON-RPC 2.0 por línea en stdin y en stdout, en UTF-8. En stdout solo se
  escriben mensajes; cualquier registro va a stderr.
- `initialize`: responde `{"protocolVersion": <la que pide el cliente, o "2025-06-18">,
  "capabilities": {"tools": {}}, "serverInfo": {"name": "pipeline", "version": "0.1.0"}}`.
- Las notificaciones (sin `id`, por ejemplo `notifications/initialized`) no se responden.
- `ping` → `{}`. `tools/list` → `{"tools": [{name, description, inputSchema}]}`.
- `tools/call` con `{name, arguments}` → `{"content": [{"type": "text", "text": <JSON del
  resultado>}]}`. Si la herramienta falla, la misma forma con `"isError": true` y un
  mensaje claro en español. No es un error JSON-RPC.
- Método desconocido → error -32601. JSON inválido → error -32700. Herramienta desconocida
  o argumentos que faltan → resultado con `isError`.

## Herramientas
Todas reciben `repo` (ruta del repositorio) cuando lo necesitan y devuelven un dict JSON.
Las descripciones se escriben para un agente: qué hace, cuándo usarla y qué devuelve.
- `comprobar_requisitos`, `crear_commit_inicial`: Python, git, repo git y primer commit.
- `comprobar_sesion_claude`: `claude auth status` → solo `{"instalado", "sesion_iniciada",
  "metodo"}`. Nunca devuelve el correo ni otros datos de la cuenta.
- `detectar_tests`, `escribir_configuracion` (pipeline.json y, si no existe, CLAUDE.md;
  no sobrescribe pipeline.json salvo con `sobrescribir: true`).
- `estado_claves`: qué variables hacen falta y si están definidas (sí/no, nunca valores).
- `preparar_env`: añade .env a .gitignore si hace falta.
- `pedir_clave`: abre en el ordenador de la persona una ventana con un campo enmascarado
  y escribe la clave en .env. Al agente solo le devuelve si se ha guardado.
- `diagnostico`: `orquestrador.py doctor`.
- `planificar` / `ejecutar`: lanzan `run --plan-only` / `execute <id>` en segundo plano y
  devuelven enseguida un identificador de proceso. `estado_proceso` dice si ha terminado,
  el código de salida, el `run_id` y las últimas líneas de la salida.
- `listar_ejecuciones`, `leer_plan`, `leer_informe`.
- La ruta de `orquestrador.py` sale de la variable `PIPELINE_ORQUESTRADOR` o de
  `~/.pipeline-wizard.json`; las herramientas que la usan también aceptan `orquestrador`.

## Convenciones
- Python 3.13, solo la biblioteca estándar. No se añaden dependencias sin acordarlo.
- Los procesos externos (git, claude, orquestrador.py) con `subprocess` y lista de
  argumentos, nunca `shell=True`.
- Claves de API: nunca pasan por el agente. Ninguna herramienta las recibe como argumento
  ni las devuelve. La única forma de guardarlas es `pedir_clave`, que las pide a la persona
  en una ventana local (tkinter, `show='•'`) lanzada como subproceso, y las escribe en el
  `.env` de la raíz solo si git lo ignora. Nunca se muestran, registran ni guardan en otro
  sitio.
- Nunca se sugiere la variable ANTHROPIC_API_KEY (para Anthropic se usa PIPELINE_ANTHROPIC_KEY).
- `planificar` siempre con `--plan-only`; nunca `--yes`, `--pr`, push ni merge.
- **Idioma: inglés.** El proyecto se está traduciendo del español al inglés: todo lo nuevo o modificado (nombres de herramientas, funciones, variables, mensajes, descripciones, comentarios, docstrings, tests y documentación) va en inglés. Los nombres de archivo ya están en inglés (`pipeline_mcp/core/`, `pipeline_mcp/mcp/tools_*.py`, `tests/test_*.py`).
- Cada funcionalidad nueva lleva sus tests en `tests/`. Los tests del servidor hablan con
  él por stdin/stdout como lo haría un cliente MCP.

## Tests
py -m unittest -q
(En esta máquina `python` apunta a la Microsoft Store: usa siempre `py`.)
