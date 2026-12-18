#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Orquestrador planificador + executor.

Un model fort (Claude) llegeix el projecte i escriu issues molt detallades.
Un model barat (DeepSeek) implementa cada issue. Els tests s'executen sols i
el model fort revisa el diff. Tu aproves el pla i el resultat final.

Ús:
  python orquestrador.py run "descripció de la funcionalitat" --repo .
  python orquestrador.py execute 20261217-183000 --repo .

Només fa servir la biblioteca estàndard de Python (cap pip install).
Les claus es llegeixen de variables d'entorn: PIPELINE_ANTHROPIC_KEY i DEEPSEEK_API_KEY.
També pots fer servir la teva subscripció de Claude Code (provider "claude_cli"): sense clau i sense cost per token.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

# --------------------------------------------------------------------------
# Configuració per defecte (es pot sobreescriure amb pipeline.json)
# --------------------------------------------------------------------------
DEFAULT_CONFIG = {
    "planner": {
        "provider": "anthropic",
        "model": "claude-opus-5-5",
        "max_tokens": 8000,
    },
    "executor": {
        "provider": "openai_compat",
        "model": "deepseek-v4-flash",
        "base_url": "https://api.deepseek.com",
        "key_env": "DEEPSEEK_API_KEY",
        "max_tokens": 8000,
    },
    # Preu en dòlars per milió de tokens: [entrada, sortida]. Comprova'ls a la web del proveïdor.
    "prices_per_million": {
        "claude-opus-5-5": [4.0, 20.0],
        "claude-sonnet-5-5": [2.0, 10.0],
        "deepseek-v4-flash": [0.3, 1.2],
    },
    "test_command": "",
    "context_files": ["CLAUDE.md", "README.md"],
    "max_issues": 8,
    "max_files_read": 12,
    "max_file_bytes": 60000,
    "max_diff_bytes": 40000,
    "max_attempts": 3,
    "max_edit_files": 6,
    "budget_usd": 3.0,
    "branch_prefix": "ia/",
    "test_timeout_s": 600,
    "binary_extensions": [
        ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".zip", ".mp4",
        ".mov", ".woff", ".woff2", ".ttf", ".otf", ".lock", ".svg",
    ],
}

SECRET_PATTERNS = [
    r"(^|/)\.env($|\.)",
    r"\.pem$",
    r"\.key$",
    r"(^|/)id_rsa",
    r"(^|/)credentials",
    r"\.p12$",
]
# Plantilles sense secrets que es pugen al repositori (.env.example, .env.deploy.example...).
ENV_TEMPLATE_SUFFIXES = (".example", ".sample", ".template")
PROTECTED_DIRS = {".git", ".pipeline"}


# Nom diferent d'ANTHROPIC_API_KEY a propòsit: si aquesta variable existeix, Claude Code deixa de fer servir
# la subscripció i et cobra per API.
DEFAULT_ANTHROPIC_KEY_ENV = "PIPELINE_ANTHROPIC_KEY"


class PipelineError(Exception):
    pass


def setup_console() -> None:
    """A Windows la consola sol fer servir cp1252/cp850 i peta amb símbols com ✗. Forcem UTF-8."""
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.kernel32.SetConsoleOutputCP(65001)
            ctypes.windll.kernel32.SetConsoleCP(65001)
        except Exception:
            pass
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def log(msg: str = "") -> None:
    try:
        print(msg, flush=True)
    except UnicodeEncodeError:
        print(str(msg).encode("ascii", "replace").decode("ascii"), flush=True)


# --------------------------------------------------------------------------
# Configuració i claus
# --------------------------------------------------------------------------
def load_env_file(path: Path) -> None:
    """Carrega un .env senzill sense sobreescriure variables ja definides."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


def load_config(repo: Path, config_path: str | None) -> dict:
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    candidate = Path(config_path) if config_path else repo / "pipeline.json"
    if candidate.is_file():
        user = json.loads(candidate.read_text(encoding="utf-8"))
        for k, v in user.items():
            if k.startswith("_"):
                continue
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
    return cfg


# --------------------------------------------------------------------------
# Cost
# --------------------------------------------------------------------------
class Costs:
    def __init__(self, prices: dict, budget: float):
        self.prices = prices
        self.budget = budget
        self.rows: dict[str, dict] = {}
        self._warned: set[str] = set()

    def add(self, role: str, model: str, tin: int, tout: int, free: bool = False) -> None:
        r = self.rows.setdefault(role, {"model": model, "in": 0, "out": 0, "usd": 0.0, "free": free})
        p = None if free else self.prices.get(model)
        if p is None and not free and model not in self._warned:
            self._warned.add(model)
            log(f"  ⚠ No tinc el preu de {model} a prices_per_million: el cost surt a 0.")
        usd = (tin * p[0] + tout * p[1]) / 1_000_000 if p else 0.0
        r["in"] += tin
        r["out"] += tout
        r["usd"] += usd

    @property
    def total(self) -> float:
        return sum(r["usd"] for r in self.rows.values())

    def check(self) -> None:
        if self.budget and self.total > self.budget:
            raise PipelineError(
                f"S'ha superat el pressupost de {self.budget:.2f} $ (portem {self.total:.3f} $). "
                "Puja budget_usd a pipeline.json o fes servir --budget si vols continuar."
            )

    def summary(self) -> str:
        lines = []
        for role, r in self.rows.items():
            if r.get("free"):
                lines.append(
                    f"- {role} ({r['model']}, subscripció): {r['in']} tokens d'entrada, {r['out']} de sortida; "
                    "no es cobra per token, compta pel teu límit d'ús"
                )
            else:
                lines.append(
                    f"- {role} ({r['model']}): {r['in']} tokens d'entrada, {r['out']} de sortida, {r['usd']:.4f} $"
                )
        lines.append(f"- Total: {self.total:.4f} $")
        return "\n".join(lines)


# --------------------------------------------------------------------------
# Clients de models
# --------------------------------------------------------------------------
def http_json(url: str, headers: dict, body: dict, timeout: int = 300, retries: int = 3) -> dict:
    data = json.dumps(body).encode("utf-8")
    last = ""
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            txt = e.read().decode("utf-8", errors="replace")[:500]
            last = f"HTTP {e.code}: {txt}"
            if e.code in (408, 429, 500, 502, 503, 504, 529) and attempt < retries:
                time.sleep(2 ** attempt * 2)
                continue
            raise PipelineError(f"Error de {url} -> {last}")
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            last = str(e)
            if attempt < retries:
                time.sleep(2 ** attempt * 2)
                continue
            raise PipelineError(f"No s'ha pogut connectar amb {url}: {last}")
    raise PipelineError(f"Error de {url}: {last}")


class AnthropicLLM:
    def __init__(self, cfg: dict, role: str, costs: Costs):
        self.cfg, self.role, self.costs = cfg, role, costs
        self.env_name = cfg.get("key_env", DEFAULT_ANTHROPIC_KEY_ENV)
        self.key = os.environ.get(self.env_name)
        if not self.key:
            raise PipelineError(f"Falta la variable d'entorn {self.env_name}.")

    def chat(self, system: str, user: str) -> str:
        body = {
            "model": self.cfg["model"],
            "max_tokens": self.cfg.get("max_tokens", 8000),
            "system": system,
            "messages": [{"role": "user", "content": user}],
        }
        headers = {
            "x-api-key": self.key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        base = self.cfg.get("base_url", "https://api.anthropic.com").rstrip("/")
        res = http_json(base + "/v1/messages", headers, body)
        text = "".join(b.get("text", "") for b in res.get("content", []) if b.get("type") == "text")
        u = res.get("usage", {})
        self.costs.add(self.role, self.cfg["model"], u.get("input_tokens", 0), u.get("output_tokens", 0))
        self.costs.check()
        return text


class OpenAICompatLLM:
    def __init__(self, cfg: dict, role: str, costs: Costs):
        self.cfg, self.role, self.costs = cfg, role, costs
        self.key = os.environ.get(cfg.get("key_env", "DEEPSEEK_API_KEY"))
        if not self.key:
            raise PipelineError(f"Falta la variable d'entorn {cfg.get('key_env', 'DEEPSEEK_API_KEY')}.")

    def chat(self, system: str, user: str) -> str:
        body = {
            "model": self.cfg["model"],
            "max_tokens": self.cfg.get("max_tokens", 8000),
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        headers = {"Authorization": f"Bearer {self.key}", "content-type": "application/json"}
        url = self.cfg["base_url"].rstrip("/") + "/chat/completions"
        res = http_json(url, headers, body)
        try:
            text = res["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError):
            raise PipelineError("Resposta inesperada de l'executor.")
        u = res.get("usage", {})
        self.costs.add(self.role, self.cfg["model"], u.get("prompt_tokens", 0), u.get("completion_tokens", 0))
        self.costs.check()
        return text


class ClaudeCLILLM:
    """Fa servir Claude Code (`claude -p`) amb la teva SUBSCRIPCIÓ, sense clau d'API ni cost per token.
    Compta pel límit d'ús del teu pla. S'executa en una carpeta buida i sense eines: només genera text."""

    def __init__(self, cfg: dict, role: str, costs: Costs):
        self.cfg, self.role, self.costs = cfg, role, costs
        self.exe = shutil.which(cfg.get("command", "claude"))
        if not self.exe:
            raise PipelineError(
                "No trobo l'ordre 'claude'. Instal·la Claude Code i inicia sessió amb la teva subscripció."
            )

    def chat(self, system: str, user: str) -> str:
        # Sense aquestes variables, Claude Code cobraria per API en lloc de fer servir la subscripció.
        env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
        with tempfile.TemporaryDirectory() as td:
            sys_file = Path(td) / "system.txt"
            sys_file.write_text(system, encoding="utf-8")
            cmd = [
                self.exe, "-p", "Answer the request given on standard input.",
                "--output-format", "json",
                "--system-prompt-file", str(sys_file),
                "--tools", "",
                "--no-session-persistence",
            ]
            if self.cfg.get("model"):
                cmd += ["--model", self.cfg["model"]]
            try:
                p = subprocess.run(
                    cmd, input=user, cwd=td, capture_output=True, text=True, encoding="utf-8", errors="replace",
                    timeout=self.cfg.get("timeout_s", 900), env=env,
                )
            except subprocess.TimeoutExpired:
                raise PipelineError("Claude Code ha tardat massa a respondre.")
        out = p.stdout.strip()
        try:
            data = json.loads(out)
        except ValueError:
            raise PipelineError(f"Resposta inesperada de claude: {(out or p.stderr)[:300]}")
        if data.get("is_error") or p.returncode != 0:
            raise PipelineError(
                f"Claude Code ha tornat un error (potser has arribat al límit de la subscripció): "
                f"{str(data.get('result', ''))[:300]}. Pots reprendre l'execució més tard amb 'execute'."
            )
        u = data.get("usage") or {}
        tin = sum(u.get(k, 0) for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
        self.costs.add(self.role, self.cfg.get("model", "claude"), tin, u.get("output_tokens", 0), free=True)
        return data.get("result", "")


class GenericCLILLM:
    """Qualsevol ordre de terminal que llegeixi el missatge per stdin i escrigui la resposta per stdout
    (per exemple, l'agent de la teva subscripció d'un altre proveïdor). Es defineix a pipeline.json:
    "command": ["ordre", "--arg", "{model}"]. No verificat amb cap eina concreta."""

    def __init__(self, cfg: dict, role: str, costs: Costs):
        self.cfg, self.role, self.costs = cfg, role, costs
        cmd = cfg.get("command")
        if not isinstance(cmd, list) or not cmd:
            raise PipelineError("El proveïdor 'cli' necessita 'command' com a llista a pipeline.json.")
        self.cmd = [str(c).replace("{model}", cfg.get("model", "")) for c in cmd]
        if not shutil.which(self.cmd[0]):
            raise PipelineError(f"No trobo l'ordre '{self.cmd[0]}'.")

    def chat(self, system: str, user: str) -> str:
        prompt = f"{system}\n\n---\n\n{user}"
        with tempfile.TemporaryDirectory() as td:
            try:
                p = subprocess.run(
                    [shutil.which(self.cmd[0])] + self.cmd[1:], input=prompt, cwd=td, capture_output=True,
                    text=True, encoding="utf-8", errors="replace", timeout=self.cfg.get("timeout_s", 900),
                )
            except subprocess.TimeoutExpired:
                raise PipelineError(f"L'ordre '{self.cmd[0]}' ha tardat massa.")
        if p.returncode != 0:
            raise PipelineError(f"'{self.cmd[0]}' ha fallat: {(p.stderr or p.stdout)[:300]}")
        self.costs.add(self.role, self.cfg.get("model", self.cmd[0]), len(prompt) // 4, len(p.stdout) // 4, free=True)
        return p.stdout


class MockLLM:
    """Respostes preparades en un fitxer JSON, per provar sense gastar tokens."""

    def __init__(self, role: str, responses: list[str], costs: Costs, model: str):
        self.role, self.responses, self.costs, self.model = role, list(responses), costs, model
        self.calls: list[tuple[str, str]] = []

    def chat(self, system: str, user: str) -> str:
        self.calls.append((system, user))
        if not self.responses:
            raise PipelineError(f"[mock] No queden respostes per a {self.role}.")
        text = self.responses.pop(0)
        self.costs.add(self.role, self.model, len(user) // 4, len(text) // 4)
        return text


def build_llms(cfg: dict, costs: Costs, mock_path: str | None):
    if mock_path:
        data = json.loads(Path(mock_path).read_text(encoding="utf-8"))
        return (
            MockLLM("planificador", data.get("planner", []), costs, cfg["planner"]["model"]),
            MockLLM("executor", data.get("executor", []), costs, cfg["executor"]["model"]),
        )
    providers = {
        "anthropic": AnthropicLLM,
        "openai_compat": OpenAICompatLLM,
        "claude_cli": ClaudeCLILLM,
        "cli": GenericCLILLM,
    }

    def make(role_key: str, role_name: str):
        name = cfg[role_key].get("provider", "openai_compat")
        if name not in providers:
            raise PipelineError(f"Proveïdor desconegut '{name}'. Opcions: {', '.join(providers)}.")
        return providers[name](cfg[role_key], role_name, costs)

    return make("planner", "planificador"), make("executor", "executor")


# --------------------------------------------------------------------------
# Utilitats: JSON i blocs d'edició
# --------------------------------------------------------------------------
def extract_json(text: str) -> dict:
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    candidate = m.group(1) if m else None
    if candidate is None:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise ValueError("no hi ha JSON")
        candidate = text[start : end + 1]
    return json.loads(candidate)


def ask_json(llm, system: str, user: str, retries: int = 1) -> dict:
    text = llm.chat(system, user)
    for i in range(retries + 1):
        try:
            return extract_json(text)
        except ValueError:
            if i == retries:
                raise PipelineError("El model no ha tornat un JSON vàlid.")
            text = llm.chat(system, user + "\n\nYour previous answer was not valid JSON. Return ONLY the JSON object.")
    raise PipelineError("El model no ha tornat un JSON vàlid.")


FILE_RE = re.compile(r"^=== FILE: (.+?) ===\n(.*?)\n=== END ===", re.S | re.M)
REPL_RE = re.compile(
    r"^=== REPLACE: (.+?) ===\n<<<<<<< FIND\n(.*?)\n=======\n(.*?)\n?>>>>>>> REPLACE\n=== END ===",
    re.S | re.M,
)


def parse_edits(text: str) -> list[dict]:
    edits = []
    spans = []
    for m in REPL_RE.finditer(text):
        edits.append({"pos": m.start(), "mode": "replace", "path": m.group(1).strip(), "find": m.group(2), "replace": m.group(3)})
        spans.append((m.start(), m.end()))
    for m in FILE_RE.finditer(text):
        if any(s <= m.start() < e for s, e in spans):
            continue
        edits.append({"pos": m.start(), "mode": "write", "path": m.group(1).strip(), "content": m.group(2) + "\n"})
    edits.sort(key=lambda e: e["pos"])
    return edits


# --------------------------------------------------------------------------
# Repositori
# --------------------------------------------------------------------------
class Repo:
    def __init__(self, path: Path, cfg: dict):
        self.root = path.resolve()
        self.cfg = cfg

    def git(self, *args: str, check: bool = True) -> str:
        p = subprocess.run(["git", *args], cwd=self.root, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if check and p.returncode != 0:
            raise PipelineError(f"git {' '.join(args)} ha fallat: {p.stderr.strip()[:400]}")
        return p.stdout

    def is_git(self) -> bool:
        p = subprocess.run(["git", "rev-parse", "--is-inside-work-tree"], cwd=self.root, capture_output=True, text=True, encoding="utf-8", errors="replace")
        return p.returncode == 0

    def is_clean(self) -> bool:
        return self.git("status", "--porcelain").strip() == ""

    def current_branch(self) -> str:
        return self.git("rev-parse", "--abbrev-ref", "HEAD").strip()

    def exclude_pipeline_dir(self) -> None:
        exclude = self.root / ".git" / "info" / "exclude"
        exclude.parent.mkdir(parents=True, exist_ok=True)
        cur = exclude.read_text(encoding="utf-8") if exclude.exists() else ""
        if ".pipeline/" not in cur.splitlines():
            exclude.write_text(cur + ("\n" if cur and not cur.endswith("\n") else "") + ".pipeline/\n", encoding="utf-8")

    def check_env_ignored(self) -> None:
        """Si hi ha .env i git no l'ignora, un 'git add -A' el pujaria. Ho evitem.
        Les plantilles (.env.example, .env.sample, .env.template) no porten secrets i es poden pujar."""
        for name in os.listdir(self.root):
            if re.match(r"\.env($|\.)", name) and not name.lower().endswith(ENV_TEMPLATE_SUFFIXES):
                p = subprocess.run(["git", "check-ignore", "-q", name], cwd=self.root)
                if p.returncode != 0:
                    raise PipelineError(
                        f"El fitxer {name} no és a .gitignore. Afegeix-l'hi abans de continuar, "
                        "perquè no es pugi per error al repositori."
                    )

    def tracked_files(self) -> list[str]:
        out = self.git("ls-files").splitlines()
        skip = set(self.cfg["binary_extensions"])
        return [f for f in out if Path(f).suffix.lower() not in skip and not is_secret(f)]

    def tree_text(self, limit: int = 500) -> str:
        files = self.tracked_files()
        extra = f"\n... i {len(files) - limit} fitxers més" if len(files) > limit else ""
        return "\n".join(files[:limit]) + extra

    def safe_path(self, rel: str) -> Path:
        rel = rel.replace("\\", "/")
        if rel.startswith("/") or re.match(r"^[A-Za-z]:", rel):
            raise PipelineError(f"Camí absolut no permès: {rel}")
        if not rel or rel.startswith("../") or "/../" in rel or rel == "..":
            raise PipelineError(f"Camí no permès: {rel}")
        p = (self.root / rel).resolve()
        try:
            parts = p.relative_to(self.root).parts
        except ValueError:
            raise PipelineError(f"Camí fora del projecte: {rel}")
        if not parts or parts[0] in PROTECTED_DIRS or is_secret("/".join(parts)):
            raise PipelineError(f"Camí protegit: {rel}")
        return p

    def read(self, rel: str) -> str | None:
        try:
            p = self.safe_path(rel)
        except PipelineError:
            return None
        if not p.is_file():
            return None
        data = p.read_bytes()
        try:
            text = data.decode("utf-8").replace("\r\n", "\n")
        except UnicodeDecodeError:
            return None
        limit = self.cfg["max_file_bytes"]
        if len(text) > limit:
            text = text[:limit] + "\n... [fitxer truncat]"
        return text

    def reset_hard(self) -> None:
        self.git("reset", "--hard", "HEAD")
        self.git("clean", "-fd")

    def staged_files(self) -> list[str]:
        return [f for f in self.git("diff", "--cached", "--name-only").splitlines() if f]


def is_secret(path: str) -> bool:
    return any(re.search(pat, path) for pat in SECRET_PATTERNS)


def numbered_files(repo: Repo, paths: list[str]) -> str:
    chunks = []
    for rel in paths:
        content = repo.read(rel)
        if content is None:
            chunks.append(f"### {rel}\n(fitxer nou o no existent)")
        else:
            chunks.append(f"### {rel}\n```\n{content}\n```")
    return "\n\n".join(chunks)


# --------------------------------------------------------------------------
# Prompts
# --------------------------------------------------------------------------
PLANNER_SYS = (
    "You are the lead engineer of a small team. A cheaper, weaker model (the executor) will implement each task you "
    "write. The executor sees ONLY the task and the files you list, never the rest of the repository nor this "
    "conversation. Your job is to understand the codebase and write tasks so precise that the executor cannot go wrong. "
    "Always answer with a single JSON object and nothing else."
)

EXECUTOR_SYS = (
    "You are a careful software engineer. Implement exactly the task you are given, nothing more. "
    "You will see the task and the current content of the files involved. "
    "Answer ONLY with edit blocks, using exactly these two formats.\n\n"
    "1) Create or fully rewrite a file:\n"
    "=== FILE: path/to/file ===\n<entire new file content>\n=== END ===\n\n"
    "2) Replace a piece of an existing file (the FIND text must appear exactly once):\n"
    "=== REPLACE: path/to/file ===\n<<<<<<< FIND\n<exact existing text>\n=======\n<new text>\n>>>>>>> REPLACE\n=== END ===\n\n"
    "Rules: touch only the files listed in the task unless strictly necessary; never touch .env or secret files; "
    "keep the code style of the project; do not add explanations outside the blocks."
)


def render_issue(issue: dict) -> str:
    files = "\n".join(f"- `{f['path']}` ({f.get('action', 'modify')})" for f in issue.get("files", []))
    steps = "\n".join(f"{i}. {s}" for i, s in enumerate(issue.get("steps", []), 1))
    acc = "\n".join(f"- [ ] {a}" for a in issue.get("acceptance", []))
    out = "\n".join(f"- {o}" for o in issue.get("out_of_scope", [])) or "- (res en especial)"
    deps = ", ".join(f"#{d}" for d in issue.get("depends_on", [])) or "cap"
    return (
        f"## #{issue['id']} {issue['title']}\n\n"
        f"**Depèn de:** {deps}\n\n"
        f"### Context\n{issue.get('context', '')}\n\n"
        f"### Fitxers\n{files}\n\n"
        f"### Passos\n{steps}\n\n"
        f"### Criteris d'acceptació\n{acc}\n\n"
        f"### Fora d'abast\n{out}\n"
    )


def validate_plan(plan: dict, max_issues: int) -> list[dict]:
    issues = plan.get("issues")
    if not isinstance(issues, list) or not issues:
        raise PipelineError("El pla no conté cap issue.")
    issues = issues[:max_issues]
    for n, it in enumerate(issues, 1):
        it["id"] = n
        for k in ("title", "files", "steps", "acceptance"):
            if not it.get(k):
                raise PipelineError(f"L'issue {n} no té el camp '{k}'.")
        for f in it["files"]:
            if not isinstance(f, dict) or not f.get("path"):
                raise PipelineError(f"L'issue {n} té un fitxer mal definit.")
        it["depends_on"] = [d for d in it.get("depends_on", []) if isinstance(d, int) and d < n]
    return issues


# --------------------------------------------------------------------------
# Fase 1: pla
# --------------------------------------------------------------------------
def make_plan(repo: Repo, cfg: dict, planner, request: str) -> dict:
    docs = []
    for name in cfg["context_files"]:
        c = repo.read(name)
        if c:
            docs.append(f"### {name}\n{c}")
    docs_txt = "\n\n".join(docs) or "(no hi ha fitxers de context)"
    tree = repo.tree_text()
    test_cmd = cfg["test_command"] or "(cap)"

    p1 = (
        f"Feature request:\n{request}\n\nProject context files:\n{docs_txt}\n\nTracked files:\n{tree}\n\n"
        f"Return JSON: {{\"files_to_read\": [\"path\", ...]}} with at most {cfg['max_files_read']} existing files "
        "you need to read to plan this change well."
    )
    r1 = ask_json(planner, PLANNER_SYS, p1)
    wanted = [f for f in r1.get("files_to_read", []) if isinstance(f, str)][: cfg["max_files_read"]]
    contents = numbered_files(repo, wanted)

    p2 = (
        f"Feature request:\n{request}\n\nProject context files:\n{docs_txt}\n\nTracked files:\n{tree}\n\n"
        f"Content of the files you asked for:\n{contents}\n\nTest command of the project: {test_cmd}\n\n"
        "Write the plan as ONE JSON object with this schema:\n"
        "{\n"
        '  "summary": "one or two sentences",\n'
        '  "issues": [\n'
        "    {\n"
        '      "id": 1, "title": "short title",\n'
        '      "context": "why this task exists and how it fits the existing code",\n'
        '      "files": [{"path": "relative/path", "action": "modify" or "create"}],\n'
        '      "steps": ["exact ordered instructions: function names, signatures, where to insert"],\n'
        '      "acceptance": ["verifiable criteria, ideally a test or command"],\n'
        '      "out_of_scope": ["things the executor must NOT do"],\n'
        '      "depends_on": [ids of earlier issues]\n'
        "    }\n"
        "  ]\n"
        "}\n\n"
        f"Rules: at most {cfg['max_issues']} issues, each touching at most 3 files, ordered by dependency. "
        "Only reference files and functions that exist in the contents shown above (or that you create). "
        "If the project has a test command, make the executor add or update tests inside the same issue. "
        "Write the issue text in the language of the feature request."
    )
    plan = ask_json(planner, PLANNER_SYS, p2)
    plan["issues"] = validate_plan(plan, cfg["max_issues"])
    return plan


# --------------------------------------------------------------------------
# Estat de l'execució
# --------------------------------------------------------------------------
class Run:
    def __init__(self, repo: Repo, run_id: str):
        self.repo = repo
        self.id = run_id
        self.dir = repo.root / ".pipeline" / run_id
        self.state_path = self.dir / "state.json"
        self.state: dict = {}

    def load(self) -> None:
        if not self.state_path.is_file():
            raise PipelineError(f"No existeix l'execució {self.id}.")
        self.state = json.loads(self.state_path.read_text(encoding="utf-8"))

    def save(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(json.dumps(self.state, ensure_ascii=False, indent=2), encoding="utf-8")

    def write_issues_md(self) -> Path:
        parts = [f"# Pla: {self.state['request']}\n", self.state.get("summary", "") + "\n"]
        parts += [render_issue(i) for i in self.state["issues"]]
        p = self.dir / "issues.md"
        p.write_text("\n".join(parts), encoding="utf-8")
        return p


# --------------------------------------------------------------------------
# Fase 2: execució
# --------------------------------------------------------------------------
def _read_text(p: Path) -> tuple[str, bool]:
    """Llegeix un fitxer UTF-8 normalitzant els salts de línia; diu si originalment feia servir CRLF."""
    raw = p.read_bytes().decode("utf-8")
    return raw.replace("\r\n", "\n"), "\r\n" in raw


def _write_text(p: Path, text: str, crlf: bool) -> None:
    """Escriu en UTF-8 conservant l'estil de salt de línia del fitxer (Windows no el canvia sense voler)."""
    text = text.replace("\r\n", "\n")
    p.write_bytes((text.replace("\n", "\r\n") if crlf else text).encode("utf-8"))


def apply_edits(repo: Repo, edits: list[dict], max_files: int) -> list[str]:
    touched: list[str] = []
    paths = {e["path"] for e in edits}
    if len(paths) > max_files:
        raise PipelineError(f"L'executor vol tocar {len(paths)} fitxers (el màxim és {max_files}).")
    for e in edits:
        p = repo.safe_path(e["path"])
        if e["mode"] == "write":
            p.parent.mkdir(parents=True, exist_ok=True)
            crlf = p.is_file() and b"\r\n" in p.read_bytes()
            _write_text(p, e["content"], crlf)
        else:
            if not p.is_file():
                raise PipelineError(f"No es pot fer REPLACE: {e['path']} no existeix.")
            cur, crlf = _read_text(p)
            n = cur.count(e["find"])
            if n != 1:
                raise PipelineError(f"El text a substituir a {e['path']} apareix {n} vegades (ha de ser 1).")
            _write_text(p, cur.replace(e["find"], e["replace"], 1), crlf)
        if e["path"] not in touched:
            touched.append(e["path"])
    return touched


def run_tests(repo: Repo, cfg: dict) -> tuple[bool, str]:
    cmd = cfg["test_command"]
    if not cmd:
        return True, "(no hi ha test_command configurat: no s'han executat tests)"
    # Evita que la caché de bytecode d'un intent anterior (mateixa mida i segon) falsegi el resultat.
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    try:
        p = subprocess.run(
            cmd, shell=True, cwd=repo.root, capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=cfg["test_timeout_s"], env=env,
        )
    except subprocess.TimeoutExpired:
        return False, f"Els tests han superat el temps màxim ({cfg['test_timeout_s']} s)."
    out = (p.stdout + "\n" + p.stderr).strip()
    return p.returncode == 0, out[-4000:]


def executor_prompt(repo: Repo, issue: dict, feedback: str | None) -> str:
    paths = [f["path"] for f in issue["files"]]
    prompt = (
        f"TASK\n{render_issue(issue)}\n\nCURRENT CONTENT OF THE FILES INVOLVED\n{numbered_files(repo, paths)}\n"
    )
    if feedback:
        prompt += (
            "\nYOUR PREVIOUS ATTEMPT WAS REJECTED. The working tree has been reset to the state shown above, "
            f"so write ALL the edits again, fixing the problem:\n{feedback}\n"
        )
    return prompt


def review(planner, repo: Repo, cfg: dict, issue: dict, diff: str, test_out: str) -> dict:
    limit = cfg["max_diff_bytes"]
    truncated = len(diff) > limit
    if truncated:
        diff = diff[:limit] + "\n... [diff truncat]"
    prompt = (
        f"You planned this task:\n{render_issue(issue)}\n\n"
        f"The executor produced this diff{' (truncated)' if truncated else ''}:\n```diff\n{diff}\n```\n\n"
        f"Test output (tail):\n{test_out}\n\n"
        "Check that the diff implements the task, respects 'out of scope', meets every acceptance criterion and "
        "introduces no obvious bug or secret. Return ONLY JSON: "
        '{"verdict": "approve" or "changes", "comments": "short and concrete if changes are needed"}'
    )
    return ask_json(planner, PLANNER_SYS, prompt)


def run_issue(repo: Repo, cfg: dict, planner, executor, issue: dict) -> tuple[bool, str]:
    feedback = None
    last_error = ""
    for attempt in range(1, cfg["max_attempts"] + 1):
        log(f"  intent {attempt}/{cfg['max_attempts']}…")
        repo.reset_hard()
        text = executor.chat(EXECUTOR_SYS, executor_prompt(repo, issue, feedback))
        edits = parse_edits(text)
        if not edits:
            feedback = last_error = "La teva resposta no tenia cap bloc d'edició vàlid. Fes servir el format exacte."
            continue
        try:
            apply_edits(repo, edits, cfg["max_edit_files"])
        except PipelineError as e:
            feedback = last_error = f"No s'ha pogut aplicar una edició: {e}"
            continue
        repo.git("add", "-A")
        bad = [f for f in repo.staged_files() if is_secret(f) or f.split("/")[0] in PROTECTED_DIRS]
        if bad:
            repo.reset_hard()
            raise PipelineError(f"S'ha intentat afegir fitxers protegits: {bad}. Aturat per seguretat.")
        if not repo.staged_files():
            feedback = last_error = "Les teves edicions no han canviat cap fitxer."
            continue
        ok, out = run_tests(repo, cfg)
        if not ok:
            feedback = last_error = f"Els tests han fallat:\n{out}"
            log("    tests: ✗")
            continue
        log("    tests: ✓")
        diff = repo.git("diff", "--cached")
        verdict = review(planner, repo, cfg, issue, diff, out)
        if str(verdict.get("verdict", "")).lower() == "approve":
            log("    revisió: aprovat")
            repo.git("commit", "-q", "-m", f"ia(#{issue['id']}): {issue['title']}")
            return True, "ok"
        feedback = last_error = f"El revisor demana canvis: {verdict.get('comments', '')}"
        log(f"    revisió: demana canvis ({verdict.get('comments', '')[:80]})")
    repo.reset_hard()
    return False, last_error[:600]


def execute_run(run: Run, cfg: dict, planner, executor, costs: Costs, make_pr: bool) -> None:
    repo = run.repo
    st = run.state
    branch = st["branch"]
    existing = repo.git("branch", "--list", branch).strip()
    if not existing:
        if not repo.is_clean():
            raise PipelineError("Hi ha canvis sense desar. Fes commit o stash abans d'executar.")
        repo.git("checkout", "-q", "-b", branch)
    else:
        repo.git("checkout", "-q", branch)

    done_ids = {i["id"] for i in st["issues"] if i["status"] == "done"}
    for issue in st["issues"]:
        if issue["status"] == "done":
            continue
        missing = [d for d in issue.get("depends_on", []) if d not in done_ids]
        if missing:
            issue["status"] = "skipped"
            issue["note"] = f"Depèn d'issues no completades: {missing}"
            run.save()
            log(f"- #{issue['id']} {issue['title']}: s'omet ({issue['note']})")
            continue
        log(f"- #{issue['id']} {issue['title']}")
        ok, note = run_issue(repo, cfg, planner, executor, issue)
        issue["status"] = "done" if ok else "failed"
        issue["note"] = note
        if ok:
            done_ids.add(issue["id"])
        st["costs"] = costs.rows
        run.save()
        if not ok:
            log(f"  ✗ no s'ha pogut completar: {note[:200]}")

    report = build_report(run, costs)
    (run.dir / "report.md").write_text(report, encoding="utf-8")
    log("\n" + report)

    if make_pr:
        try:
            repo.git("push", "-u", "origin", branch)
            out = subprocess.run(
                ["gh", "pr", "create", "--fill", "--body-file", str(run.dir / "report.md")],
                cwd=repo.root, capture_output=True, text=True,
            )
            log(out.stdout.strip() or out.stderr.strip())
        except PipelineError as e:
            log(f"No s'ha pogut crear la PR: {e}")


def build_report(run: Run, costs: Costs) -> str:
    st = run.state
    mark = {"done": "✓", "failed": "✗", "skipped": "↷", "pending": "·"}
    lines = [f"# Informe de l'execució {run.id}", "", f"Petició: {st['request']}", f"Branca: `{st['branch']}`", ""]
    lines.append("## Issues")
    for i in st["issues"]:
        extra = f" — {i['note']}" if i.get("note") and i["status"] != "done" else ""
        lines.append(f"- {mark.get(i['status'], '?')} #{i['id']} {i['title']}{extra}")
    lines += ["", "## Cost", costs.summary(), "", "## Següent pas",
              f"Revisa els canvis amb `git log --oneline {st['base_branch']}..{st['branch']}` i "
              f"`git diff {st['base_branch']}..{st['branch']}`. Prova l'aplicació abans de fer el merge."]
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Ordres
# --------------------------------------------------------------------------
def preflight(repo: Repo, need_clean: bool = True) -> None:
    if not repo.is_git():
        raise PipelineError(f"{repo.root} no és un repositori git.")
    repo.check_env_ignored()
    repo.exclude_pipeline_dir()
    if need_clean and not repo.is_clean():
        raise PipelineError("Hi ha canvis sense desar al projecte. Fes commit o stash abans de començar.")


def confirm(question: str) -> bool:
    try:
        return input(question + " [s/N] ").strip().lower() in ("s", "si", "sí", "y", "yes")
    except EOFError:
        return False


def cmd_run(args) -> int:
    repo_path = Path(args.repo)
    load_env_file(repo_path / ".env")
    repo = Repo(repo_path, {})
    cfg = load_config(repo.root, args.config)
    if args.budget is not None:
        cfg["budget_usd"] = args.budget
    repo.cfg = cfg
    preflight(repo)
    costs = Costs(cfg["prices_per_million"], cfg["budget_usd"])
    planner, executor = build_llms(cfg, costs, args.mock)

    log("Llegint el projecte i escrivint el pla…")
    plan = make_plan(repo, cfg, planner, args.request)
    run_id = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    run = Run(repo, run_id)
    run.state = {
        "request": args.request,
        "summary": plan.get("summary", ""),
        "base_branch": repo.current_branch(),
        "branch": f"{cfg['branch_prefix']}{run_id}",
        "issues": [dict(i, status="pending") for i in plan["issues"]],
        "costs": costs.rows,
    }
    run.save()
    md = run.write_issues_md()
    log(f"\nPla guardat a {md}\n")
    log(md.read_text(encoding="utf-8"))
    log(f"Cost del pla fins ara: {costs.total:.4f} $")

    if args.plan_only:
        log(f"\nQuan el vulguis executar: python orquestrador.py execute {run_id} --repo {args.repo}")
        return 0
    if not args.yes and not confirm("\nAproves el pla i començo a executar?"):
        log(f"D'acord. Pots editar {run.dir / 'state.json'} i executar-lo després amb: execute {run_id}")
        return 0
    execute_run(run, cfg, planner, executor, costs, args.pr)
    return 0


def cmd_execute(args) -> int:
    repo_path = Path(args.repo)
    load_env_file(repo_path / ".env")
    repo = Repo(repo_path, {})
    cfg = load_config(repo.root, args.config)
    if args.budget is not None:
        cfg["budget_usd"] = args.budget
    repo.cfg = cfg
    run = Run(repo, args.run_id)
    run.load()
    preflight(repo, need_clean=run.state["branch"] != repo.current_branch())
    costs = Costs(cfg["prices_per_million"], cfg["budget_usd"])
    for role, row in run.state.get("costs", {}).items():
        costs.rows[role] = row
    planner, executor = build_llms(cfg, costs, args.mock)
    execute_run(run, cfg, planner, executor, costs, args.pr)
    return 0


def key_env_of(section: dict) -> str:
    if section.get("key_env"):
        return section["key_env"]
    return DEFAULT_ANTHROPIC_KEY_ENV if section.get("provider") == "anthropic" else "DEEPSEEK_API_KEY"


def cmd_doctor(args) -> int:
    """Comprova l'entorn sense gastar tokens ni mostrar mai cap clau."""
    repo_path = Path(args.repo)
    load_env_file(repo_path / ".env")
    repo = Repo(repo_path, {})
    results: list[tuple[bool, str]] = []

    results.append((sys.version_info >= (3, 9), f"Python {sys.version_info.major}.{sys.version_info.minor} (cal 3.9 o més)"))
    git_ok = subprocess.run(["git", "--version"], capture_output=True).returncode == 0 if _has("git") else False
    results.append((git_ok, "git instal·lat"))
    if not repo.root.is_dir():
        results.append((False, f"La carpeta {repo.root} no existeix"))
        return _print_doctor(results)
    is_git = git_ok and repo.is_git()
    results.append((is_git, f"{repo.root} és un repositori git"))

    cfg_file = Path(args.config) if args.config else repo.root / "pipeline.json"
    results.append((cfg_file.is_file(), f"Hi ha configuració ({cfg_file.name})"))
    try:
        cfg = load_config(repo.root, args.config)
    except (ValueError, OSError) as e:
        results.append((False, f"pipeline.json no es pot llegir: {e}"))
        return _print_doctor(results)
    repo.cfg = cfg

    if is_git:
        results.append((repo.is_clean(), "L'arbre de treball és net (sense canvis pendents)"))
        try:
            repo.check_env_ignored()
            results.append((True, "Cap .env fora de .gitignore"))
        except PipelineError as e:
            results.append((False, str(e)))
        branch = repo.current_branch()
        results.append((True, f"Branca actual: {branch}"))

    for role in ("planner", "executor"):
        sec = cfg[role]
        prov = sec.get("provider", "openai_compat")
        if prov in ("claude_cli", "cli"):
            exe = (sec.get("command", "claude") if prov == "claude_cli" else (sec.get("command") or [""])[0])
            results.append((_has(exe), f"El {role} fa servir la subscripció: ordre '{exe}' disponible"))
            if prov == "claude_cli" and os.environ.get("ANTHROPIC_API_KEY"):
                results.append((True, "Nota: ANTHROPIC_API_KEY existeix al teu entorn; el pipeline la treu en cridar Claude Code"))
            continue
        env = key_env_of(sec)
        results.append((bool(os.environ.get(env)), f"Clau del {role} ({sec['model']}) a la variable {env}"))
        if prov != "anthropic" and not sec.get("base_url"):
            results.append((False, f"El {role} no té base_url"))
        if sec["model"] not in cfg["prices_per_million"]:
            results.append((False, f"Falta el preu de {sec['model']} a prices_per_million (el cost sortirà a 0)"))

    if cfg["test_command"]:
        ok, out = run_tests(repo, cfg) if is_git else (False, "")
        results.append((ok, f"Els tests passen ({cfg['test_command']})" + ("" if ok else f":\n{out[-600:]}")))
    else:
        results.append((False, "No hi ha test_command: sense tests, el filtre automàtic és molt més fluix"))
    return _print_doctor(results)


def _has(cmd: str) -> bool:
    from shutil import which
    return which(cmd) is not None


def _print_doctor(results: list[tuple[bool, str]]) -> int:
    for ok, text in results:
        log(f"{'✓' if ok else '✗'} {text}")
    failed = [t for ok, t in results if not ok]
    log("\nTot a punt." if not failed else f"\n{len(failed)} punt(s) per arreglar.")
    return 0 if not failed else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Planificador (Claude) + executor (DeepSeek)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("doctor", help="comprova l'entorn sense gastar tokens")
    d.add_argument("--repo", default=".")
    d.add_argument("--config", default=None)
    d.set_defaults(func=cmd_doctor)

    def common(p):
        p.add_argument("--repo", default=".", help="carpeta del projecte (repositori git)")
        p.add_argument("--config", default=None, help="fitxer pipeline.json")
        p.add_argument("--budget", type=float, default=None, help="pressupost màxim en dòlars")
        p.add_argument("--mock", default=None, help="respostes simulades (JSON) per provar sense gastar")
        p.add_argument("--pr", action="store_true", help="en acabar, pujar la branca i crear la PR amb gh")

    r = sub.add_parser("run", help="planifica i executa una funcionalitat")
    r.add_argument("request", help="descripció de la funcionalitat en una o dues frases")
    r.add_argument("--yes", action="store_true", help="aprova el pla sense preguntar")
    r.add_argument("--plan-only", action="store_true", help="només escriu el pla")
    common(r)
    r.set_defaults(func=cmd_run)

    e = sub.add_parser("execute", help="executa (o reprèn) un pla ja creat")
    e.add_argument("run_id")
    common(e)
    e.set_defaults(func=cmd_execute)

    args = ap.parse_args(argv)
    setup_console()
    try:
        return args.func(args)
    except PipelineError as err:
        log(f"\nError: {err}")
        return 1
    except KeyboardInterrupt:
        log("\nAturat. Pots reprendre l'execució amb el mateix identificador.")
        return 130


if __name__ == "__main__":
    sys.exit(main())
