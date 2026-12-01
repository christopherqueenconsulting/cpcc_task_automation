"""Print a ``.env`` file as shell ``export`` lines that keep every value literal.

``run.sh`` used to load ``.env`` with ``set -a; source .env``. Bash expands ``$name``
inside double quotes, so ``INSTRUCTOR_PASS="ab$cd&ef"`` reached the app as ``ab&ef``
and the login failed. This module reads the file with python-dotenv, which keeps a
bare ``$`` as a character, and quotes each value with :func:`shlex.quote` so that
``eval`` in the shell sets it exactly.

Interpolation is off: ``${NAME}`` is kept as written too, in single, double or no
quotes. (python-dotenv's default would expand it, even inside single quotes.)

Usage (what ``run.sh`` does)::

    eval "$(poetry run python -m cqc_cpcc.utilities.dotenv_export .env)"
"""

from __future__ import annotations

import re
import shlex
import sys
from pathlib import Path

from dotenv import dotenv_values

_SHELL_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def shell_exports(path: str | Path) -> str:
    """Return one ``export NAME='value'`` line per variable in the ``.env`` at ``path``.

    Lines without a value (``NAME`` alone) and names the shell cannot export are
    skipped. Nothing is printed for a missing file.
    """
    lines = []
    for name, value in dotenv_values(path, interpolate=False).items():
        if value is None or not _SHELL_NAME.fullmatch(name):
            continue
        lines.append(f"export {name}={shlex.quote(value)}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    path = args[0] if args else ".env"
    output = shell_exports(path)
    if output:
        sys.stdout.write(output + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
