"""Register a raw MCP response in data/<dataset>/raw/<capture>/manifest.json.

    python3 scripts/add_snapshot.py <file> --tool get_workout_by_id --args '{"workout_id": "…"}' \
        --fetched-at 2026-10-06T11:45+08:00 [--capture transcribed] [--server Taxuspt/garmin_mcp] [--note …]

The file must already sit in the capture folder (copy it there first). This only computes
the sha256 and adds or replaces that file's manifest entry; it never edits or deletes the
snapshot itself, and refuses to replace an entry whose file content has changed unless
--replace is given (an earlier capture must not be silently overwritten).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

# sync_raw / sync_converted: written by sync.py from python-garminconnect (the web page's sync button)
CAPTURES = {"mcp_result_file", "transcribed", "synthetic", "sync_raw", "sync_converted"}


def add(file: Path, tool: str, args: dict, fetched_at: str, capture: str, server: str, note=None, replace=False) -> dict:
    if capture not in CAPTURES:
        raise SystemExit(f"capture must be one of {sorted(CAPTURES)}")
    json.loads(file.read_text())  # must be valid JSON
    manifest_file = file.parent / "manifest.json"
    manifest = json.loads(manifest_file.read_text()) if manifest_file.exists() else {"files": []}
    entry = {"file": file.name, "tool": tool, "args": args, "fetched_at": fetched_at, "capture": capture,
             "sha256": hashlib.sha256(file.read_bytes()).hexdigest(), "mcp_server": server}
    if note:
        entry["note"] = note
    old = next((e for e in manifest["files"] if e["file"] == file.name), None)
    if old and old["sha256"] != entry["sha256"] and not replace:
        raise SystemExit(f"{file.name} is already registered with a different sha256; save the new capture under a new name")
    manifest["files"] = [e for e in manifest["files"] if e["file"] != file.name] + [entry]
    manifest_file.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    return entry


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("file", type=Path)
    p.add_argument("--tool", required=True)
    p.add_argument("--args", default="{}", help="the MCP tool arguments as JSON")
    p.add_argument("--fetched-at", required=True, help="ISO time with +08:00 offset")
    p.add_argument("--capture", default="transcribed")
    p.add_argument("--server", default="Taxuspt/garmin_mcp")
    p.add_argument("--note")
    p.add_argument("--replace", action="store_true")
    a = p.parse_args(argv)
    entry = add(a.file, a.tool, json.loads(a.args), a.fetched_at, a.capture, a.server, a.note, a.replace)
    print(f"✓ {a.file.resolve().parent.name}/{entry['file']} {entry['sha256'][:12]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
