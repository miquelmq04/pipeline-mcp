import json
import tempfile
import unittest
from pathlib import Path

from pipeline_mcp.logica.configuracion import (
    detectar_orden_tests,
    escribir_archivos,
    existe_claude_md,
    existe_pipeline,
    generar_pipeline,
    leer_numero,
    pipeline_a_texto,
    plantilla_claude_md,
    precios_por_defecto,
)


def _escribir(ruta: Path, contenido: str) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(contenido, encoding="utf-8")


def _pipeline_repo() -> dict:
    ruta = Path(__file__).resolve().parent.parent / "pipeline.json"
    with open(ruta, encoding="utf-8") as f:
        return json.load(f)


class DetectarOrdenTestsTests(unittest.TestCase):
    def test_package_json_con_script_test(self):
        with tempfile.TemporaryDirectory() as tmp:
            _escribir(Path(tmp) / "package.json", json.dumps({"scripts": {"test": "jest"}}))
            self.assertEqual(detectar_orden_tests(tmp), "npm test")

    def test_package_json_sin_scripts_continua(self):
        with tempfile.TemporaryDirectory() as tmp:
            _escribir(Path(tmp) / "package.json", json.dumps({"name": "demo"}))
            _escribir(Path(tmp) / "go.mod", "module demo\n")
            self.assertEqual(detectar_orden_tests(tmp), "go test ./...")

    def test_pytest_ini(self):
        with tempfile.TemporaryDirectory() as tmp:
            _escribir(Path(tmp) / "pytest.ini", "[pytest]\n")
            self.assertEqual(detectar_orden_tests(tmp), "pytest")

    def test_pyproject_con_pytest(self):
        with tempfile.TemporaryDirectory() as tmp:
            _escribir(
                Path(tmp) / "pyproject.toml",
                "[tool.pytest.ini_options]\ntestpaths = [\"tests\"]\n",
            )
            self.assertEqual(detectar_orden_tests(tmp), "pytest")

    def test_go_mod(self):
        with tempfile.TemporaryDirectory() as tmp:
            _escribir(Path(tmp) / "go.mod", "module demo\n")
            self.assertEqual(detectar_orden_tests(tmp), "go test ./...")

    def test_carpeta_tests_windows(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "tests").mkdir()
            self.assertEqual(detectar_orden_tests(tmp, "win32"), "py -m unittest -q")

    def test_carpeta_tests_linux(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "tests").mkdir()
            self.assertEqual(detectar_orden_tests(tmp, "linux"), "python -m unittest -q")

    def test_test_py_en_raiz(self):
        with tempfile.TemporaryDirectory() as tmp:
            _escribir(Path(tmp) / "test_algo.py", "import unittest\n")
            self.assertEqual(detectar_orden_tests(tmp, "linux"), "python -m unittest -q")

    def test_carpeta_vacia(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(detectar_orden_tests(tmp), "")


class LeerNumeroTests(unittest.TestCase):
    def test_coma_decimal(self):
        self.assertEqual(leer_numero("3,5"), 3.5)

    def test_texto_invalido(self):
        self.assertIsNone(leer_numero("abc"))

    def test_negativo(self):
        self.assertIsNone(leer_numero("-1"))

    def test_cero_con_minimo_exclusivo(self):
        self.assertIsNone(leer_numero("0", minimo_exclusivo=True))


class GenerarPipelineTests(unittest.TestCase):
    def test_claves_y_valores_por_defecto(self):
        repo = _pipeline_repo()
        datos = generar_pipeline(
            "py -m unittest -q",
            dict(repo["planner"]),
            dict(repo["executor"]),
            precios_por_defecto(),
            3,
        )
        self.assertEqual(
            list(datos.keys()),
            [
                "test_command",
                "context_files",
                "planner",
                "executor",
                "prices_per_million",
                "max_issues",
                "max_attempts",
                "budget_usd",
            ],
        )
        esperado = json.loads(json.dumps(repo))
        esperado.pop("_nota", None)
        if isinstance(esperado.get("prices_per_million"), dict):
            esperado["prices_per_million"].pop("_nota", None)
        self.assertEqual(datos, esperado)

    def test_ignora_claves_extra(self):
        repo = _pipeline_repo()
        executor = dict(repo["executor"])
        executor["api_key"] = "x"
        datos = generar_pipeline(
            "py -m unittest -q",
            dict(repo["planner"]),
            executor,
            precios_por_defecto(),
            3,
        )
        self.assertNotIn("api_key", datos["executor"])

    def test_deepseek_recibe_max_tokens(self):
        executor = {
            "provider": "openai_compat",
            "model": "deepseek-v4-flash",
            "base_url": "https://api.deepseek.com",
            "key_env": "DEEPSEEK_API_KEY",
        }
        datos = generar_pipeline("", {"provider": "claude_cli", "model": "opus"}, executor, {}, 3)
        self.assertEqual(datos["executor"]["max_tokens"], 32000)
        self.assertNotIn("max_tokens", datos["planner"])

    def test_otro_proveedor_sin_max_tokens(self):
        executor = {
            "provider": "openai_compat",
            "model": "x/y",
            "base_url": "https://openrouter.ai/api/v1",
            "key_env": "OPENROUTER_API_KEY",
        }
        datos = generar_pipeline("", {"provider": "claude_cli", "model": "opus"}, executor, {}, 3)
        self.assertNotIn("max_tokens", datos["executor"])

    def test_pipeline_a_texto(self):
        texto = pipeline_a_texto({"a": 1, "b": "ñ"})
        self.assertTrue(texto.endswith("\n"))
        self.assertEqual(json.loads(texto), {"a": 1, "b": "ñ"})

    def test_plantilla_claude_md(self):
        texto = plantilla_claude_md("Demo", "py -m unittest -q")
        self.assertTrue(texto.startswith("# Demo\n"))
        for seccion in ("## Qué hace", "## Estructura", "## Convenciones", "## Tests"):
            self.assertIn(seccion, texto)
        self.assertIn("py -m unittest -q", texto)


class EscribirArchivosTests(unittest.TestCase):
    def test_pipeline_existente_lanza_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            _escribir(Path(tmp) / "pipeline.json", "{}\n")
            with self.assertRaises(FileExistsError):
                escribir_archivos(tmp, "nuevo\n")

    def test_sobrescribe_pipeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "pipeline.json"
            _escribir(ruta, "{}\n")
            escritas = escribir_archivos(tmp, "nuevo\n", sobrescribir=True)
            self.assertEqual(ruta.read_text(encoding="utf-8"), "nuevo\n")
            self.assertIn(str(ruta), escritas)

    def test_nunca_sobrescribe_claude_md(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta_claude = Path(tmp) / "CLAUDE.md"
            _escribir(ruta_claude, "original\n")
            escritas = escribir_archivos(tmp, "pipe\n", "nueva plantilla\n")
            self.assertEqual(ruta_claude.read_text(encoding="utf-8"), "original\n")
            self.assertNotIn(str(ruta_claude), escritas)

    def test_existe_pipeline_y_claude_md(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertFalse(existe_pipeline(tmp))
            self.assertFalse(existe_claude_md(tmp))
            _escribir(Path(tmp) / "pipeline.json", "{}\n")
            _escribir(Path(tmp) / "CLAUDE.md", "# Demo\n")
            self.assertTrue(existe_pipeline(tmp))
            self.assertTrue(existe_claude_md(tmp))


if __name__ == "__main__":
    unittest.main()
