"""The bundled orchestrator's doctor accepts committed .env templates but not a real .env."""
import os, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUNDLED = ROOT / 'pipeline_mcp' / 'bundled' / 'orquestrador.py'

ENV_LINE_OK = '✓ Cap .env fora de .gitignore'
TEMPLATES = ('.env.example', '.env.deploy.example', '.env.sample', '.env.template')


def git(repo, *args):
    subprocess.run(
        ['git', '-c', 'user.name=Test', '-c', 'user.email=test@example.com',
         '-c', 'core.autocrlf=false', *args],
        cwd=repo, check=True, capture_output=True,
    )


def doctor(repo):
    env = dict(os.environ, PYTHONIOENCODING='utf-8')
    p = subprocess.run(
        [sys.executable, str(BUNDLED), 'doctor', '--repo', str(repo)],
        capture_output=True, text=True, encoding='utf-8', env=env, timeout=120,
    )
    return p.stdout + p.stderr


class TestDoctorEnvCheck(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self._tmp.name)
        git(self.repo, 'init', '-q')
        for name in TEMPLATES:
            (self.repo / name).write_text('API_KEY=\n', encoding='utf-8')
        (self.repo / '.gitignore').write_text('.env\n', encoding='utf-8')
        git(self.repo, 'add', '-A')
        git(self.repo, 'commit', '-q', '-m', 'init')

    def tearDown(self):
        self._tmp.cleanup()

    def test_tracked_templates_pass(self):
        out = doctor(self.repo)
        self.assertIn(ENV_LINE_OK, out)
        for name in TEMPLATES:
            self.assertNotIn(f'El fitxer {name} no és a .gitignore', out)

    def test_unignored_env_still_fails(self):
        (self.repo / '.gitignore').write_text('', encoding='utf-8')
        git(self.repo, 'commit', '-q', '-am', 'drop ignore')
        (self.repo / '.env').write_text('X=1\n', encoding='utf-8')
        out = doctor(self.repo)
        self.assertNotIn(ENV_LINE_OK, out)
        self.assertIn('El fitxer .env no és a .gitignore', out)

    def test_ignored_env_passes(self):
        (self.repo / '.env').write_text('X=1\n', encoding='utf-8')
        self.assertIn(ENV_LINE_OK, doctor(self.repo))


if __name__ == '__main__':
    unittest.main()
