# pipeline-mcp

## Qué es

pipeline-mcp es un servidor MCP que da a tu agente (Claude Code, Codex, Cursor…) herramientas para configurar y ejecutar el pipeline de `orquestrador.py` (skill pipeline-setup) en cualquier repositorio.

El agente hace de intermediario contigo: la directora (un modelo fuerte) planifica y revisa, y la ejecutora (un modelo barato) implementa cada issue.

Sin interfaz gráfica y sin dependencias: solo la biblioteca estándar de Python.

## Requisitos

- Python 3.10 o más.
- tkinter para `pedir_clave` (en Linux puede hacer falta el paquete `python3-tk`).
- git.
- Un agente compatible con MCP.
- El `orquestrador.py` de la skill pipeline-setup.
- Para la directora: la suscripción de Claude con Claude Code instalado y la sesión iniciada, o una clave de API de Anthropic en `PIPELINE_ANTHROPIC_KEY` (usa siempre `PIPELINE_ANTHROPIC_KEY`; nunca `ANTHROPIC_API_KEY`).
- Para la ejecutora: una clave de DeepSeek u otro proveedor compatible con OpenAI.

## Instalación

Recomendado con pipx:

```bash
pipx install git+<URL-del-repositorio>
```

Con pip:

```bash
pip install git+<URL-del-repositorio>
```

Desde una copia local:

```bash
pip install .
```

Después tendrás la orden `pipeline-mcp`; comprueba la versión con:

```bash
pipeline-mcp --version
```

No hace falta clonar el repositorio ni usar `PYTHONPATH`.

## Registro en tu agente

Claude Code:

```bash
claude mcp add pipeline -s user -e PIPELINE_ORQUESTRADOR=/ruta/a/orquestrador.py -- pipeline-mcp
```

Codex, en `~/.codex/config.toml`:

```toml
[mcp_servers.pipeline]
command = "pipeline-mcp"
env = { PIPELINE_ORQUESTRADOR = "/ruta/a/orquestrador.py" }
```

Cursor, en `~/.cursor/mcp.json`:

```json
{"mcpServers": {"pipeline": {"command": "pipeline-mcp", "env": {"PIPELINE_ORQUESTRADOR": "/ruta/a/orquestrador.py"}}}}
```

En lugar de la variable de entorno, también puedes usar `pipeline-mcp --orquestrador /ruta/a/orquestrador.py` o «ruta_orquestador» en `~/.pipeline-wizard.json`.

## Herramientas

| Herramienta | Qué hace |
| --- | --- |
| `comprobar_requisitos` | Comprueba que la carpeta exista, sea un repositorio git y tenga commit inicial. |
| `crear_commit_inicial` | Crea el primer commit si falta. |
| `comprobar_sesion_claude` | Dice si Claude Code está instalado y con sesión iniciada, sin datos de la cuenta. |
| `detectar_tests` | Detecta la orden de tests del proyecto. |
| `escribir_configuracion` | Escribe `pipeline.json` y, si no existe, `CLAUDE.md`. |
| `estado_claves` | Qué variables de clave hacen falta y si están definidas, nunca sus valores. |
| `preparar_env` | Añade `.env` a `.gitignore` si hace falta. |
| `pedir_clave` | Abre una ventana local con el campo enmascarado y guarda la clave en `.env`. |
| `diagnostico` | Ejecuta `orquestrador.py doctor`. |
| `planificar` | Lanza `run --plan-only` en segundo plano. |
| `ejecutar` | Lanza `execute <id>` en segundo plano. |
| `estado_proceso` | Si ha terminado, el código de salida, el `run_id` y las últimas líneas. |
| `listar_ejecuciones` | Lista las ejecuciones del repositorio. |
| `leer_plan` | Devuelve el plan de una ejecución. |
| `leer_informe` | Devuelve el informe de una ejecución. |

## Cómo se trabaja

> Configura el pipeline en C:/proyectos/mi-app y planifica: añadir exportación a CSV del listado de clientes.

1. El agente comprueba los requisitos y la sesión de Claude.
2. Escribe la configuración.
3. Prepara el `.env` y te pide la clave con `pedir_clave` (la escribes tú, en la ventana).
4. Ejecuta el diagnóstico.
5. Planifica.
6. Revisas el plan con el agente (`leer_plan`).
7. Ejecuta y sigues el proceso con `estado_proceso`.
8. Lee el informe.
9. Revisas la rama `ia/<id>` y la fusionas tú.

## Seguridad

- Las claves nunca pasan por el agente: ninguna herramienta las recibe ni las devuelve; solo `pedir_clave` las pide en una ventana local y las escribe en `.env` si git lo ignora.
- Planifica siempre con `--plan-only`.
- Nunca se hace push ni merge: la fusión la haces tú.

## Coste orientativo

En las pruebas, entre 0,01 y 0,30 $ de ejecutora por funcionalidad; el de la directora depende de si usas suscripción o API. `budget_usd` en `pipeline.json` pone un límite.

## Consejos

- Pide funcionalidades concretas.
- Mejor issues pequeñas.
- Con DeepSeek, `escribir_configuracion` ya pone `max_tokens` 32000.
