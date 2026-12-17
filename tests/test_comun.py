import json
import tempfile
import unittest
from pathlib import Path

from pipeline_mcp.mcp.comun import (
    PROPIEDAD_REPO,
    VARIABLE_ORQUESTRADOR,
    esquema,
    resolver_orquestrador,
    ruta_repo,
)
from pipeline_mcp.mcp.protocolo import ErrorHerramienta


class TestComun(unittest.TestCase):
    def test_ruta_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ErrorHerramienta):
                ruta_repo({})
            with self.assertRaises(ErrorHerramienta):
                ruta_repo({"repo": ""})
            with self.assertRaises(ErrorHerramienta):
                ruta_repo({"repo": str(Path(tmp) / "no-existe")})
            self.assertEqual(ruta_repo({"repo": tmp}), str(Path(tmp).resolve()))

    def test_resolver_orquestrador(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            a = base / "a.py"
            a.write_text("", encoding="utf-8")
            b = base / "b.py"
            b.write_text("", encoding="utf-8")
            c = base / "c.py"
            c.write_text("", encoding="utf-8")
            ajustes = base / "ajustes.json"
            ajustes.write_text(
                json.dumps({"ruta_orquestador": str(c)}), encoding="utf-8"
            )

            # El argumento tiene prioridad sobre el entorno.
            self.assertEqual(
                resolver_orquestrador(
                    {"orquestrador": str(a)},
                    entorno={VARIABLE_ORQUESTRADOR: str(b)},
                    ruta_ajustes=ajustes,
                ),
                str(a.resolve()),
            )
            # El entorno tiene prioridad sobre los ajustes.
            self.assertEqual(
                resolver_orquestrador(
                    {},
                    entorno={VARIABLE_ORQUESTRADOR: str(b)},
                    ruta_ajustes=ajustes,
                ),
                str(b.resolve()),
            )
            # Sin argumento ni entorno se usan los ajustes.
            self.assertEqual(
                resolver_orquestrador({}, entorno={}, ruta_ajustes=ajustes),
                str(c.resolve()),
            )
            # Sin nada se lanza ErrorHerramienta mencionando la variable.
            with self.assertRaises(ErrorHerramienta) as ctx:
                resolver_orquestrador(
                    {},
                    entorno={},
                    ruta_ajustes=str(base / "inexistente.json"),
                )
            self.assertIn("PIPELINE_ORQUESTRADOR", str(ctx.exception))
            # Una ruta inexistente se rechaza.
            with self.assertRaises(ErrorHerramienta) as ctx:
                resolver_orquestrador(
                    {"orquestrador": str(base / "no-existe.py")},
                    entorno={},
                    ruta_ajustes=ajustes,
                )
            self.assertIn("No se encuentra", str(ctx.exception))

    def test_esquema(self):
        resultado = esquema({"repo": PROPIEDAD_REPO}, ["repo"])
        self.assertEqual(resultado["type"], "object")
        self.assertEqual(resultado["required"], ["repo"])
        self.assertEqual(resultado["properties"], {"repo": PROPIEDAD_REPO})


if __name__ == "__main__":
    unittest.main()
