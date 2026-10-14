"""Write one `export NAME=value` line into the project's .env.local (gitignored), for keys the
user pastes on the 「同步」 page. Other lines are kept; the file stays readable by its owner only."""

from __future__ import annotations

import os
import re
from pathlib import Path


def save(path: Path, name: str, value: str, environ=os.environ) -> None:
    if not re.fullmatch(r"[A-Za-z0-9_\-]+", value):
        raise ValueError("value must be letters, digits, '-' or '_' only")
    lines = path.read_text().splitlines() if path.exists() else []
    kept = [line for line in lines if not re.match(rf"\s*(export\s+)?{re.escape(name)}=", line)]
    path.write_text("\n".join(kept + [f"export {name}={value}"]) + "\n")
    os.chmod(path, 0o600)
    environ[name] = value  # takes effect now; run_server.sh reads the file on the next start
