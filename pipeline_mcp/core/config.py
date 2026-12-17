import json
import sys
from pathlib import Path


def detectar_orden_tests(raiz: str, plataforma: str | None = None) -> str:
    plataforma = plataforma or sys.platform
    p = Path(raiz)

    package_json = p / "package.json"
    if package_json.exists():
        data = None
        try:
            with open(package_json, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            data = None
        if isinstance(data, dict):
            scripts = data.get("scripts")
            if isinstance(scripts, dict):
                test = scripts.get("test")
                if isinstance(test, str) and test:
                    return "npm test"

    if (p / "pytest.ini").exists() or (p / "conftest.py").exists():
        return "pytest"

    pyproject = p / "pyproject.toml"
    if pyproject.exists():
        try:
            texto = pyproject.read_text(encoding="utf-8", errors="replace")
        except OSError:
            texto = ""
        if "[tool.pytest" in texto:
            return "pytest"

    if (p / "go.mod").exists():
        return "go test ./..."

    if (p / "tests").is_dir() or any(p.glob("test_*.py")):
        if plataforma.startswith("win"):
            return "py -m unittest -q"
        return "python -m unittest -q"

    return ""


def precios_por_defecto() -> dict:
    return {
        "claude-opus-5-5": [4.0, 20.0],
        "claude-sonnet-5-5": [2.0, 10.0],
        "deepseek-v4-flash": [0.3, 1.2],
    }


def leer_numero(texto: str, minimo_exclusivo: bool = False) -> float | None:
    try:
        numero = float(texto.strip().replace(",", "."))
    except (ValueError, AttributeError):
        return None
    if numero < 0:
        return None
    if minimo_exclusivo and numero <= 0:
        return None
    return numero


CLAVES_PERMITIDAS = ("provider", "model", "base_url", "key_env", "command", "max_tokens")

# DeepSeek razona por defecto y el razonamiento cuenta para max_tokens: con el
# límite de 8000 del orquestador las issues grandes se quedan cortadas.
MAX_TOKENS_DEEPSEEK = 32000


def _limpiar_config(config: dict) -> dict:
    limpio = {clave: config[clave] for clave in CLAVES_PERMITIDAS if clave in config}
    if "max_tokens" not in limpio and "api.deepseek.com" in str(limpio.get("base_url", "")):
        limpio["max_tokens"] = MAX_TOKENS_DEEPSEEK
    return limpio


def generar_pipeline(
    test_command: str,
    planner: dict,
    executor: dict,
    precios: dict,
    budget_usd: float,
    context_files: list[str] | None = None,
) -> dict:
    if context_files is None:
        context_files = ["CLAUDE.md", "README.md"]
    return {
        "test_command": test_command.strip(),
        "context_files": list(context_files),
        "planner": _limpiar_config(planner),
        "executor": _limpiar_config(executor),
        "prices_per_million": {
            modelo: [float(a), float(b)] for modelo, (a, b) in precios.items()
        },
        "max_issues": 8,
        "max_attempts": 3,
        "budget_usd": float(budget_usd),
    }


def pipeline_a_texto(datos: dict) -> str:
    return json.dumps(datos, indent=2, ensure_ascii=False) + "\n"


def plantilla_claude_md(nombre_proyecto: str, test_command: str) -> str:
    orden = test_command.strip() if test_command and test_command.strip() else "(escribe aquí la orden de tests)"
    return (
        f"# {nombre_proyecto}\n"
        "\n"
        "## Qué hace\n"
        "Describe en dos o tres frases qué hace el proyecto.\n"
        "\n"
        "## Estructura\n"
        "Explica cómo están organizadas las carpetas y los archivos principales.\n"
        "\n"
        "## Convenciones\n"
        "Anota el estilo de código, los nombres y las reglas que conviene respetar.\n"
        "\n"
        "## Tests\n"
        f"Orden de tests: {orden}\n"
    )


def existe_pipeline(raiz: str) -> bool:
    return (Path(raiz) / "pipeline.json").exists()


def existe_claude_md(raiz: str) -> bool:
    return (Path(raiz) / "CLAUDE.md").exists()


def escribir_archivos(
    raiz: str,
    texto_pipeline: str,
    texto_claude_md: str | None = None,
    sobrescribir: bool = False,
) -> list[str]:
    p = Path(raiz)
    ruta_pipeline = p / "pipeline.json"
    if ruta_pipeline.exists() and not sobrescribir:
        raise FileExistsError(str(ruta_pipeline))

    escritas = []
    with open(ruta_pipeline, "w", encoding="utf-8", newline="\n") as f:
        f.write(texto_pipeline)
    escritas.append(str(ruta_pipeline))

    if texto_claude_md is not None:
        ruta_claude_md = p / "CLAUDE.md"
        if not ruta_claude_md.exists():
            with open(ruta_claude_md, "w", encoding="utf-8", newline="\n") as f:
                f.write(texto_claude_md)
            escritas.append(str(ruta_claude_md))

    return escritas
