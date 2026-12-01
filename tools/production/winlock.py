"""Windows replacements for fcntl.flock used on VPS3 (laptop port 28/10/2026).

msvcrt.locking locks a byte range of an open handle; the lock is released when
the handle closes, so a crashed worker never leaves a stale lock behind.
"""
import msvcrt
import os
import time
from contextlib import contextmanager
from pathlib import Path


def _try_lock(stream):
    stream.seek(0)
    try:
        msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        return True
    except OSError:
        return False


@contextmanager
def file_lock(path, blocking=True, busy_message="Lock busy"):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = open(path, "a+")
    try:
        while not _try_lock(stream):
            if not blocking:
                raise ValueError(busy_message)
            time.sleep(0.2)
        try:
            yield stream
        finally:
            try:
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            except OSError:
                pass
    finally:
        stream.close()


FFDIR = r"C:\PhongBanAI\tools\ffmpeg"


def ensure_tool_path():
    """ffmpeg/ffprobe are not on the laptop's system PATH; add them for this process tree only."""
    parts = os.environ.get("PATH", "").split(os.pathsep)
    if FFDIR not in parts:
        os.environ["PATH"] = FFDIR + os.pathsep + os.environ.get("PATH", "")


def ensure_utf8_mode():
    """VPS3 code uses read_text()/print() without encodings; on Windows that needs UTF-8 mode.
    Re-run the same command under `python -X utf8` when it is off. Returns only in UTF-8 mode."""
    import subprocess
    import sys
    if sys.flags.utf8_mode:
        return
    env = dict(os.environ, PYTHONUTF8="1")
    raise SystemExit(subprocess.run([sys.executable, "-X", "utf8", *sys.argv], env=env).returncode)
