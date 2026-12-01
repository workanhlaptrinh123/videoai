"""PhongBanAI production worker for the laptop (replaces VPS3's two systemd units).

Started hidden by the Task Scheduler task "PhongBanAI-Production-Worker" (at logon,
auto-restart). One process serves the live queue (state\\workflow.sqlite3) and the
isolated pilot queue (state\\production-pilot.sqlite3); pilot jobs never touch the
Sheet, Drive, Telegram or social posting. Agents only submit/status/wait.
Log: C:\\PhongBanAI\\state\\production-worker.log
"""
import datetime
import json
import os
import sys
import time
import traceback
from logging.handlers import RotatingFileHandler
import logging
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))
os.environ.setdefault("PYTHONUTF8", "1")

from winlock import file_lock, ensure_tool_path  # noqa: E402

ensure_tool_path()
LOG = ROOT / "state" / "production-worker.log"
handler = RotatingFileHandler(LOG, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
log = logging.getLogger("pbai-worker")
log.addHandler(handler)
log.setLevel(logging.INFO)

if sys.stdout is None:  # pythonw: no console
    sys.stdout = open(ROOT / "state" / "production-worker.stdout.log", "a", encoding="utf-8", buffering=1)
    sys.stderr = sys.stdout


def main():
    if os.environ.get("OPENCLAW_SHELL") == "exec":
        raise SystemExit("worker is owned by the PhongBanAI-Production-Worker task; agents may only submit/status/wait")
    from aid_production import Production
    with file_lock(ROOT / "state" / "production-worker.instance.lock", blocking=False,
                   busy_message="another production worker is already running"):
        log.info("worker started pid=%s python=%s utf8=%s", os.getpid(), sys.executable, sys.flags.utf8_mode)
        heartbeat = 0
        while True:
            busy = False
            for pilot in (False, True):
                production = None
                try:
                    production = Production(pilot=pilot)
                    result = production.tick()
                    if result.get("state") != "IDLE":
                        busy = True
                        log.info("%s job=%s state=%s step=%s", "pilot" if pilot else "live",
                                 result.get("job"), result.get("state"), result.get("step"))
                except ValueError as exc:
                    log.warning("%s: %s", "pilot" if pilot else "live", str(exc)[:300])
                except Exception:
                    log.error("%s crashed:\n%s", "pilot" if pilot else "live", traceback.format_exc()[-3000:])
                    time.sleep(10)
                finally:
                    if production is not None:
                        production.close()
            if time.time() - heartbeat > 600:
                heartbeat = time.time()
                (ROOT / "state" / "production-worker.heartbeat").write_text(
                    datetime.datetime.now().astimezone().isoformat(), encoding="utf-8")
            if not busy:
                time.sleep(5)


if __name__ == "__main__":
    try:
        main()
    except ValueError as exc:
        log.info("exit: %s", exc)
    except SystemExit:
        raise
    except Exception:
        log.error("fatal:\n%s", traceback.format_exc()[-3000:])
        raise SystemExit(1)
