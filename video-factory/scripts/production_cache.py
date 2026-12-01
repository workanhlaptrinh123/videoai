"""Atomic, content-verified asset cache shared by preparation jobs on one machine.

Laptop port 28/10/2026: Windows lock (msvcrt) instead of fcntl; ffmpeg from tools\\ffmpeg on PATH.
"""
import sys
import hashlib
import json
import os
import shutil
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "tools" / "production"))
from winlock import file_lock, ensure_tool_path  # noqa: E402

ensure_tool_path()


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


class Cache:
    def __init__(self, root=None):
        self.root = Path(root or ROOT / ".production-cache")
        self.root.mkdir(parents=True, exist_ok=True)

    def get(self, kind, inputs, build, ttl=None):
        key = hashlib.sha256(json.dumps([kind, inputs], sort_keys=True).encode()).hexdigest()
        dest = self.root / key
        with file_lock(self.root / (key + ".lock")):
            try:
                data = json.loads((dest / "cache.json").read_text())
                fresh = ttl is None or time.time() - data["created"] < ttl
                if fresh and all((dest / name).is_file() and sha(dest / name) == value for name, value in data["files"].items()):
                    return dest, data["metadata"], True
            except (OSError, ValueError, KeyError):
                pass
            with tempfile.TemporaryDirectory(dir=self.root, prefix="build-") as tmp:
                work = Path(tmp) / "entry"
                work.mkdir()
                metadata = build(work)
                files = {str(p.relative_to(work)): sha(p) for p in work.rglob("*") if p.is_file()}
                if not files:
                    raise ValueError("Cache builder produced no files")
                (work / "cache.json").write_text(json.dumps({"created": time.time(), "files": files, "metadata": metadata}))
                if dest.exists():
                    shutil.rmtree(dest)
                os.replace(work, dest)
            return dest, metadata, False


def copy_asset(source, dest):
    """Copy, never hard-link: job edits must not mutate another job's cached asset."""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, dest)
