"""Write one `export NAME=value` line into the project's .env.local (gitignored), for keys the
user pastes on the 「同步」 page. Other lines are kept; the file stays readable by its owner only."""

from __future__ import annotations

import os
import re
from pathlib import Path


def private(path: Path) -> None:
    """Owner-only permissions where the file system allows it (Azure Files over SMB may not)."""
    try:
        os.chmod(path, 0o700 if path.is_dir() else 0o600)
    except OSError:
        pass


def load(path: Path, environ=os.environ) -> list:
    """Read `export NAME=value` lines into the environment (values already set win). Returns the names.

    run_server.sh sources the file itself; a container has no shell wrapper, so server.py calls this."""
    names = []
    if not path.exists():
        return names
    for line in path.read_text().splitlines():
        m = re.fullmatch(r"\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)=(.*)", line)
        if m and not line.lstrip().startswith("#"):
            environ.setdefault(m.group(1), m.group(2).strip().strip("'\""))
            names.append(m.group(1))
    return names


def save(path: Path, name: str, value: str, environ=os.environ) -> None:
    if not re.fullmatch(r"[A-Za-z0-9_\-]+", value):
        raise ValueError("value must be letters, digits, '-' or '_' only")
    lines = path.read_text().splitlines() if path.exists() else []
    kept = [line for line in lines if not re.match(rf"\s*(export\s+)?{re.escape(name)}=", line)]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(kept + [f"export {name}={value}"]) + "\n")
    private(path)
    environ[name] = value  # takes effect now; run_server.sh reads the file on the next start
