"""Install missing Python deps into the production worker interpreter and retry once."""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REQUIREMENTS = HERE / "requirements.txt"


def pip_python(executable=None):
    """pythonw.exe cannot run pip reliably; use the same venv python.exe."""
    exe = Path(executable or sys.executable)
    if exe.name.lower() == "pythonw.exe":
        return exe.with_name("python.exe")
    return exe


def is_missing_module_error(exc):
    return isinstance(exc, ModuleNotFoundError)


def pip_install_cmd(executable=None):
    return [str(pip_python(executable)), "-m", "pip", "install", "-r", str(REQUIREMENTS)]


def install_requirements(executable=None, timeout=300):
    if not REQUIREMENTS.is_file():
        return {"ok": False, "error": "requirements.txt missing", "path": str(REQUIREMENTS), "cmd": []}
    cmd = pip_install_cmd(executable)
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "pip timeout", "cmd": cmd, "returncode": None}
    stdout = (out.stdout or "")[-2000:]
    stderr = (out.stderr or "")[-2000:]
    return {
        "ok": out.returncode == 0,
        "returncode": out.returncode,
        "cmd": cmd,
        "stdout": stdout,
        "stderr": stderr,
        "error": None if out.returncode == 0 else (stderr.strip() or stdout.strip() or f"pip exit {out.returncode}")[:500],
    }
