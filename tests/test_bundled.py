import fnmatch, py_compile, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUNDLED = ROOT / 'pipeline_mcp' / 'bundled' / 'orquestrador.py'


class TestBundled(unittest.TestCase):
    def test_file_exists(self):
        self.assertTrue(BUNDLED.is_file())
        self.assertTrue(
            (ROOT / 'pipeline_mcp' / 'bundled' / '__init__.py').is_file()
        )

    def test_compiles(self):
        with tempfile.TemporaryDirectory() as tmp:
            py_compile.compile(
                str(BUNDLED),
                cfile=str(Path(tmp) / 'orq.pyc'),
                doraise=True,
            )

    def test_common_points_to_it(self):
        from pipeline_mcp.mcp.common import BUNDLED_ORCHESTRATOR

        self.assertEqual(
            Path(BUNDLED_ORCHESTRATOR).resolve(),
            BUNDLED.resolve(),
        )


@unittest.skipUnless(
    sys.version_info >= (3, 11), 'tomllib requires Python 3.11'
)
class TestBundledPackaging(unittest.TestCase):
    def test_include_pattern_matches_bundled(self):
        import tomllib

        with open(ROOT / 'pyproject.toml', 'rb') as f:
            data = tomllib.load(f)
        patterns = data['tool']['setuptools']['packages']['find']['include']
        self.assertTrue(
            any(
                fnmatch.fnmatch('pipeline_mcp.bundled', p)
                for p in patterns
            )
        )


if __name__ == '__main__':
    unittest.main()
