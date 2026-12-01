"""Small local cache for deterministic presenter assets.

The cache is deliberately optional and never contains API keys. A cache miss
falls through to the existing generation path, so it cannot make a first run
slower or change the output format.
"""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import tempfile


VERSION = "pbai-local-cache-v1"


def digest(source, chunk_size=1024 * 1024):
    """Return a stable content digest for a local file."""
    h = sha256()
    try:
        with Path(source).open("rb") as handle:
            while True:
                chunk = handle.read(chunk_size)
                if not chunk:
                    break
                h.update(chunk)
    except OSError:
        return ""
    return h.hexdigest()


def enabled():
    value = os.environ.get("PBAI_DISABLE_CACHE", "").strip().casefold()
    return value not in {"1", "true", "yes", "on"}


def root():
    base = (os.environ.get("LOCALAPPDATA") or
            os.environ.get("XDG_CACHE_HOME") or
            str(Path.home() / ".cache"))
    return Path(base) / "PhongBanAI" / "cache"


def key(*values):
    digest = sha256()
    digest.update(VERSION.encode("utf-8"))
    for value in values:
        digest.update(b"\0")
        digest.update(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                 separators=(",", ":")).encode("utf-8"))
    return digest.hexdigest()


def file(kind, identity, suffix):
    return root() / kind / (identity + suffix)


def copy_from(source, destination):
    """Copy a cached file if it is valid; return whether it was used."""
    if not enabled() or not source.is_file() or source.stat().st_size == 0:
        return False
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
        return True
    except OSError:
        return False


def copy_to(source, destination):
    """Atomically place a generated file in the cache when possible."""
    if not enabled() or not source.is_file() or source.stat().st_size == 0:
        return False
    temporary = None
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(prefix=".cache-", suffix=destination.suffix,
                                         dir=destination.parent, delete=False) as handle:
            temporary = Path(handle.name)
        shutil.copyfile(source, temporary)
        os.replace(temporary, destination)
        return True
    except OSError:
        if temporary:
            temporary.unlink(missing_ok=True)
        return False


def read_json(source):
    if not enabled() or not source.is_file():
        return None
    try:
        return json.loads(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None


def write_json(data, destination):
    if not enabled():
        return False
    temporary = None
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(prefix=".cache-", suffix=".json",
                                         dir=destination.parent, mode="w",
                                         encoding="utf-8", delete=False) as handle:
            temporary = Path(handle.name)
            json.dump(data, handle, ensure_ascii=False, separators=(",", ":"))
            handle.write("\n")
        os.replace(temporary, destination)
        return True
    except OSError:
        if temporary:
            temporary.unlink(missing_ok=True)
        return False
