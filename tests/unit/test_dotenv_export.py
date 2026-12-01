#  Copyright (c) 2024. Christopher Queen Consulting LLC (http://www.ChristopherQueenConsulting.com/)

"""run.sh loads .env through dotenv_export so a ``$`` in a password survives."""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

from cqc_cpcc.utilities.dotenv_export import main, shell_exports

REPO_ROOT = Path(__file__).resolve().parents[2]
CLEAN_ENV = {"PATH": "/usr/bin:/bin"}

# Synthetic values only. Each one breaks under `set -a; source .env`.
TRICKY = {
    "INSTRUCTOR_PASS": "ab$cd&ef",
    "SINGLE": "x$y'z",
    "SPACES": "two  words $HOME",
    "BACKTICK": "a`whoami`b",
    "BRACED_DOUBLE": "ab${HOME}cd",
    "BRACED_SINGLE": "ab${HOME}cd",
    "BRACED_BARE": "ab${HOME}cd",
}

ENV_TEXT = (
    "# comment line\n"
    'INSTRUCTOR_PASS="ab$cd&ef"\n'
    "SINGLE='x$y\\'z'\n"
    'SPACES="two  words $HOME"\n'
    'BACKTICK="a`whoami`b"\n'
    'BRACED_DOUBLE="ab${HOME}cd"\n'
    "BRACED_SINGLE='ab${HOME}cd'\n"
    "BRACED_BARE=ab${HOME}cd\n"
    "export EXPORTED=plain\n"
    "NO_VALUE\n"
)


def _write_env(tmp_path: Path) -> Path:
    path = tmp_path / ".env"
    path.write_text(ENV_TEXT)
    return path


def _bash(script: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", "-c", script], capture_output=True, check=True, env=CLEAN_ENV
    )


def _bash_values(exports: str, names) -> dict:
    """Eval the exports in a clean bash, as run.sh does, and read each name back."""
    reads = [f'printf "%s\\0" "${{{n}}}"' for n in names]
    script = "\n".join([exports, *reads])
    out = _bash(script)
    return dict(zip(names, out.stdout.decode().split("\0")[:-1]))


@pytest.mark.unit
def test_bash_source_drops_the_dollar_part(tmp_path):
    """The bug: bash `source` turns "ab$cd&ef" into "ab&ef"."""
    if not shutil.which("bash"):
        pytest.skip("bash not available")
    path = tmp_path / ".env"
    path.write_text('INSTRUCTOR_PASS="ab$cd&ef"\n')
    script = f'set -a; source "{path}"; set +a; printf %s "$INSTRUCTOR_PASS"'
    out = _bash(script)
    assert out.stdout.decode() == "ab&ef"


@pytest.mark.unit
def test_exports_keep_values_literal_in_bash(tmp_path):
    if not shutil.which("bash"):
        pytest.skip("bash not available")
    exports = shell_exports(_write_env(tmp_path))
    values = _bash_values(exports, list(TRICKY) + ["EXPORTED"])
    assert values == {**TRICKY, "EXPORTED": "plain"}


@pytest.mark.unit
def test_skips_names_without_a_value_and_missing_files(tmp_path):
    exports = shell_exports(_write_env(tmp_path))
    assert "NO_VALUE" not in exports
    assert shell_exports(tmp_path / "missing.env") == ""


@pytest.mark.unit
def test_main_prints_exports(tmp_path, capsys):
    assert main([str(_write_env(tmp_path))]) == 0
    assert "export INSTRUCTOR_PASS='ab$cd&ef'" in capsys.readouterr().out


@pytest.mark.unit
def test_run_sh_does_not_source_env():
    text = (REPO_ROOT / "run.sh").read_text()
    assert not re.search(r"^\s*(source|\.)\s+\.env", text, re.MULTILINE)
    assert "cqc_cpcc.utilities.dotenv_export" in text
