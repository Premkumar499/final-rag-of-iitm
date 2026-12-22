"""Atomic local storage, deterministic JSON serialization, and fingerprinting."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any


def canonical_json_dumps(obj: Any) -> str:
    """Serialize to deterministic UTF-8 JSON with sorted keys and strict finite numbers."""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, allow_nan=False)


def write_atomic_text(target: Path, content: str) -> None:
    """Write text atomically via a temporary file on the same filesystem."""
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(
        dir=str(target.parent), prefix=f".{target.name}.", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, target)
    except Exception:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise


def write_atomic_json(target: Path, data: Any) -> None:
    """Write pretty-printed deterministic JSON atomically."""
    content = json.dumps(data, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n"
    write_atomic_text(target, content)


def write_atomic_jsonl(target: Path, records: list[dict[str, Any]]) -> None:
    """Write deterministic JSONL with a trailing newline atomically."""
    lines = [canonical_json_dumps(r) for r in records]
    content = ("\n".join(lines) + "\n") if lines else ""
    write_atomic_text(target, content)


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def compute_run_fingerprint(input_files: list[Path], schema_version: str = "phase3-v1") -> str:
    """Compute a deterministic fingerprint from input file hashes and schema version."""
    h = hashlib.sha256()
    h.update(schema_version.encode("utf-8"))
    for p in sorted(input_files):
        if p.exists():
            h.update(p.name.encode("utf-8"))
            h.update(sha256_file(p).encode("utf-8"))
    return h.hexdigest()[:16]
