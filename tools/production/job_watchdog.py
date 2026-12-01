"""PhongBanAI job watchdog (Anh Nhuần, 23/11/2026): every 5 minutes push stalled video jobs forward.

Run by Task Scheduler "PhongBanAI-Job-Watchdog" (venv pythonw, every 5 min). Log: state\\job-watchdog.log,
status: state\\watchdog\\status.json, retry/nudge memory: state\\watchdog\\state.json.

What it does (live queue only, jobs active in the last WINDOW_HOURS):
1. Worker health: heartbeat stale > 30 min -> (re)start task PhongBanAI-Production-Worker.
2. Agent handoffs (aid-video / aid-visual outbox *-handoff.json) and vN scripts in aid-coordinator /
   aid-video outbox that are NEWER than what the worker has: build/locate the vN script, run
   `inherit-check`; content unchanged (Gate 1 inherited) or a real approval file exists -> `submit`.
   Content changed -> never submit; nudge the coordinator to ask Anh (Gate 1).
3. Worker BLOCKED on a technical step -> `retry` (max 3 per job version, >= 5 min apart), then nudge.
4. NEEDS_REVISION / BLOCKED_QA / delivery pending with nothing newer -> nudge the coordinator.
Nudge = state file state\\watchdog\\pending\\<job>.json + one `openclaw agent` turn in the separate
session agent:aid-coordinator:watchdog (not the Telegram group); max 1 per job per 15 min, 4 per day.
Never: approves content, posts, edits the Sheet, touches AUTOPOST_PAUSE, PA->PD, runs run/worker.
Stop everything: create state\\watchdog\\PAUSE. Stop one job: create state\\watchdog\\hold\\<job_id>.
"""
import datetime
import glob
import json
import logging
import os
import re
import subprocess
import sys
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))
from winlock import file_lock  # noqa: E402

PY = str(ROOT / ".venv" / "Scripts" / "python.exe")
CLI = str(HERE / "aid_production.py")
STATE = ROOT / "state"
WD = STATE / "watchdog"
WS = ROOT / "openclaw" / "workspaces"
DB = STATE / "workflow.sqlite3"
WINDOW_HOURS = 96
MAX_RETRIES = 3
RETRY_GAP = 300
NUDGE_GAP = 900
NUDGES_PER_DAY = 4
SETTLE = 300          # leave files/jobs alone for 5 min after the last change (agent may be mid-work)
HEARTBEAT_STALE = 1800
EXCLUDE_PREFIXES = ("elon-", "codex-benefits")   # owner: Elon reruns only on command; codex abandoned
STOP_WORDS = ("CANCEL", "STOP", "ABANDON", "HOLD", "DONE", "QA_PASS", "SUBMITTED", "READY_FOR_REVIEW",
              "READY_FOR_PUBLICATION")
STALL_WORDS = ("BLOCKED", "AWAITING", "READY_FOR_SUBMIT", "READY_FOR_WORKER", "PENDING", "WAITING")
NOWIN = 0x08000000

WD.mkdir(parents=True, exist_ok=True)
(WD / "hold").mkdir(exist_ok=True)
(WD / "pending").mkdir(exist_ok=True)
log = logging.getLogger("pbai-watchdog")
_h = RotatingFileHandler(STATE / "job-watchdog.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
_h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
log.addHandler(_h)
log.setLevel(logging.INFO)
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w")
    sys.stderr = sys.stdout


def vnum(v):
    m = re.match(r"v(\d+)$", str(v or ""))
    return int(m.group(1)) if m else 0


def load(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except Exception:
        return default


def cli(*args, timeout=180):
    run = subprocess.run([PY, "-X", "utf8", CLI, *args], capture_output=True, text=True, encoding="utf-8",
                         errors="replace", timeout=timeout, creationflags=NOWIN, cwd=str(ROOT),
                         stdin=subprocess.DEVNULL)
    out = (run.stdout or "").strip()
    try:
        data = json.loads(out.splitlines()[-1]) if out else {}
    except Exception:
        data = {"raw": out[-500:]}
    if run.returncode and not data:
        data = {"ok": False, "error": (run.stderr or out)[-500:]}
    if run.returncode:
        data.setdefault("ok", False)
        data.setdefault("error", (run.stderr or out)[-500:])
    return data


def held(job):
    return (job.startswith(EXCLUDE_PREFIXES) or (WD / "hold" / job).exists())


def db_jobs(path=DB):
    import sqlite3
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=10)
    rows = {}
    for job, version, state, step, payload, updated in con.execute(
            "SELECT job,version,state,step,payload,updated FROM production_jobs"):
        try:
            p = json.loads(payload)
        except Exception:
            p = {}
        rows[job] = dict(job=job, version=version, state=state, step=step, payload=p, updated=updated)
    con.close()
    return rows


def worker_health(status):
    hb = STATE / "production-worker.heartbeat"
    age = time.time() - hb.stat().st_mtime if hb.exists() else 1e9
    status["worker_heartbeat_age_s"] = int(age)
    if age < HEARTBEAT_STALE:
        return
    q = subprocess.run(["schtasks", "/Query", "/TN", "PhongBanAI-Production-Worker", "/FO", "CSV", "/NH"],
                       capture_output=True, text=True, creationflags=NOWIN)
    if "Running" in (q.stdout or ""):
        log.warning("worker heartbeat stale %ds while task Running -> restart", age)
        subprocess.run(["schtasks", "/End", "/TN", "PhongBanAI-Production-Worker"], capture_output=True,
                       creationflags=NOWIN)
        time.sleep(3)
    else:
        log.warning("worker task not running (heartbeat %ds) -> start", age)
    subprocess.run(["schtasks", "/Run", "/TN", "PhongBanAI-Production-Worker"], capture_output=True,
                   creationflags=NOWIN)
    status["actions"].append("worker restarted")


def nudge(mem, key, job, reason, detail):
    n = mem.setdefault("nudges", {}).setdefault(key, [])
    now = time.time()
    n[:] = [t for t in n if now - t < 86400]
    pending = dict(job_id=job, key=key, reason=reason, detail=detail,
                   at=datetime.datetime.now().astimezone().isoformat(timespec="seconds"))
    (WD / "pending" / f"{job}.json").write_text(json.dumps(pending, ensure_ascii=False, indent=2), encoding="utf-8")
    if n and now - n[-1] < NUDGE_GAP:
        return False
    if len(n) >= NUDGES_PER_DAY:
        log.info("nudge cap reached for %s (%s); pending file only", key, reason)
        return False
    n.append(now)
    msg = WD / "pending" / f"{job}.nudge.txt"
    msg.write_text(
        "[WATCHDOG PhongBanAI — tin tự động, không phải Anh nhắn]\n"
        f"Job {job} đang đứng: {reason}.\nChi tiết: {detail}\n"
        f"File trạng thái: {WD / 'pending' / (job + '.json')}\n"
        "Việc cần làm: đẩy job đi tiếp theo AGENTS.md (mục SUBMIT WORKER / WATCHDOG): sửa kỹ thuật, tạo ảnh, "
        "ghi kịch bản vN, submit/retry worker. KHÔNG tự duyệt nội dung mới (lời đọc/tiêu đề/caption đổi -> trình "
        "Anh duyệt Gate 1 trong nhóm Telegram, một tin ngắn). Không đăng, không đổi PA->PD, không chạm AUTOPOST_PAUSE. "
        "Nếu Anh đã yêu cầu dừng job này: tạo file " + str(WD / "hold" / job) + " rồi thôi. "
        "Chỉ nhắn Telegram khi cần Anh duyệt nội dung hoặc khi đã có kết quả cuối.\n", encoding="utf-8")
    oc = os.environ.get("OPENCLAW_CMD") or "openclaw"
    out = open(WD / "nudge-agent.log", "a", encoding="utf-8")
    subprocess.Popen([oc, "agent", "--agent", "aid-coordinator", "--session-key", "agent:aid-coordinator:watchdog",
                      "--message-file", str(msg), "--json", "--timeout", "900"],
                     stdout=out, stderr=out, stdin=subprocess.DEVNULL, cwd=str(ROOT),
                     creationflags=NOWIN | 0x00000200)  # CREATE_NEW_PROCESS_GROUP: survives this run
    log.info("NUDGE coordinator job=%s reason=%s", job, reason)
    return True


def candidates(jobs):
    """Newest pending (job, version) per job from agent handoffs and outbox scripts."""
    found = {}
    cutoff = time.time() - WINDOW_HOURS * 3600
    files = []
    for agent in ("aid-video", "aid-visual"):
        files += [(f, "handoff") for f in glob.glob(str(WS / agent / "outbox" / "*-handoff.json"))]
    for agent in ("aid-coordinator", "aid-video"):
        files += [(f, "script") for f in glob.glob(str(WS / agent / "outbox" / "*-v*-script.json"))]
    for f, kind in files:
        mt = os.path.getmtime(f)
        if mt < cutoff:
            continue
        d = load(f, {}) or {}
        job, ver = d.get("job_id"), d.get("version")
        if not job or not vnum(ver):
            continue
        state = str(d.get("state", "")) + " " + str(d.get("status", ""))
        if kind == "handoff":
            up = state.upper()
            if any(w in up for w in STOP_WORDS):
                if any(w in up for w in ("CANCEL", "STOP", "ABANDON", "HOLD")):
                    found.setdefault(job, {})["stopped_v"] = max(vnum(ver), found.get(job, {}).get("stopped_v", 0))
                continue
            if not any(w in up for w in STALL_WORDS):
                continue
        elif "title" not in d or "scenes" not in d:
            continue
        cur = found.setdefault(job, {})
        entry = cur.setdefault(vnum(ver), {"version": ver, "files": [], "mtime": 0})
        entry["files"].append((kind, f, d))
        entry["mtime"] = max(entry["mtime"], mt)
    return found


def build_script(job, ver, entry, jobs):
    """Return a script path for job/ver: an existing outbox script, or one built from the handoff."""
    scripts = [f for k, f, d in entry["files"] if k == "script"]
    coord = [f for f in scripts if "aid-coordinator" in f]
    if coord or scripts:
        return (coord or scripts)[0], "existing"
    handoffs = [d for k, f, d in entry["files"] if k == "handoff"]
    h = handoffs[0]
    src = h.get("approved_content_source") or h.get("approved_script_source") or h.get("approved_script")
    if not src or not Path(src).is_file():
        cur = jobs.get(job)
        src = cur and cur["payload"].get("script")
    base = load(src) if src else None
    if not base:
        return None, "no approved base script"
    script = json.loads(json.dumps(base))
    script["version"] = ver
    imgs = h.get("visual_assets") or h.get("images") or h.get("scene_images") or []
    if isinstance(imgs, str):
        imgs = [imgs]
    if not imgs and h.get("visual_asset"):
        imgs = [h["visual_asset"]]
    imgs = [i if isinstance(i, str) else (i.get("path") or i.get("image")) for i in imgs]
    scenes = script.get("scenes") or []
    credit = h.get("visual_source") or h.get("image_source") or "Ảnh minh họa, không phản ánh hiện trạng dự án"
    if imgs:
        if len(imgs) != len(scenes) or not all(i and Path(i).is_file() for i in imgs):
            return None, f"{len(imgs)} image(s) for {len(scenes)} scene(s) or missing file"
        for sc, img in zip(scenes, imgs):
            for k in ("pexels_query", "local_footage", "image"):
                sc.pop(k, None)
            sc["image"] = img
            sc["image_source"] = credit[:160]
    else:
        for sc in scenes:
            if sc.get("image") and not Path(sc["image"]).is_file():
                return None, "scene image missing"
            if sc.get("pexels_query") and sc.get("local_footage"):
                sc.pop("local_footage")     # worker needs exactly one source; Pexels = licensed stock
    out = WS / "aid-coordinator" / "outbox" / f"{job}-{ver}-script.json"
    if out.exists():
        return str(out), "existing"
    out.write_text(json.dumps(script, ensure_ascii=False, indent=2), encoding="utf-8")
    log.info("built %s from %s (images=%d)", out.name, Path(src).name, len(imgs))
    return str(out), "built"


def try_submit(mem, job, ver, entry, jobs, status):
    path, how = build_script(job, ver, entry, jobs)
    if not path:
        nudge(mem, f"{job}:{ver}:build", job, f"handoff {ver} chưa đủ để submit", how)
        return
    approval = Path(path).with_name(f"{job}-{ver}-approval.json")
    sd = load(path, {}) or {}
    if any(sc.get("image_prompt") and not str(sc.get("image") or "").strip() for sc in sd.get("scenes") or []):
        # images not generated yet -> fast lane does images + submit in one go (Gate 1 still enforced inside)
        if not approval.exists():
            chk = cli("inherit-check", "--script", path)
            if not chk.get("ok"):
                nudge(mem, f"{job}:{ver}:gate1", job, f"kịch bản {ver} có image_prompt nhưng chưa có Gate 1",
                      f"script={path}")
                return
        mv = [PY, "-X", "utf8", str(HERE / "make_video.py"), "--script", path, "--no-wait"] + \
             (["--approval", str(approval)] if approval.exists() else [])
        try:
            run = subprocess.run(mv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                 timeout=900, stdin=subprocess.DEVNULL, cwd=str(ROOT), creationflags=NOWIN)
            line = (run.stdout.strip().splitlines() or ["{}"])[-1]
            res = json.loads(line) if line.startswith("{") else {"ok": False, "error": run.stderr[-300:]}
        except Exception as exc:  # noqa: BLE001
            res = {"ok": False, "error": str(exc)}
        if res.get("ok"):
            log.info("FASTLANE job=%s %s -> %s timings=%s", job, ver, res.get("state"), res.get("timings"))
            status["actions"].append(f"{job} {ver}: fast lane images+submit ({res.get('state')})")
            (WD / "pending" / f"{job}.json").unlink(missing_ok=True)
        else:
            err = str(res.get("error") or res.get("errors") or res)[:300]
            log.warning("fast lane failed job=%s %s: %s", job, ver, err)
            nudge(mem, f"{job}:{ver}:fastlane", job, f"fast lane {ver} lỗi", err)
        return
    args = ["submit", "--script", path] + (["--approval", str(approval)] if approval.exists() else [])
    if not approval.exists():
        chk = cli("inherit-check", "--script", path)
        if not chk.get("ok"):
            diff = chk.get("diff") or chk.get("error") or chk.get("reason")
            log.info("job=%s %s content changed -> needs Gate 1, not submitting (%s)", job, ver, str(diff)[:200])
            nudge(mem, f"{job}:{ver}:gate1", job, f"kịch bản {ver} đổi nội dung, cần Anh duyệt Gate 1",
                  f"script={path}; diff={str(diff)[:300]}")
            status["actions"].append(f"{job} {ver}: needs Gate 1")
            return
    res = cli(*args)
    if res.get("state") in ("QUEUED", "RUNNING") or res.get("job") == job and not res.get("error"):
        log.info("SUBMIT job=%s %s -> %s (%s)", job, ver, res.get("state"), how)
        status["actions"].append(f"{job} {ver}: submitted ({res.get('state')})")
        (WD / "pending" / f"{job}.json").unlink(missing_ok=True)
    else:
        err = str(res.get("error") or res)[:300]
        log.warning("submit failed job=%s %s: %s", job, ver, err)
        nudge(mem, f"{job}:{ver}:submit", job, f"submit {ver} bị từ chối", err)
        status["actions"].append(f"{job} {ver}: submit failed")


def main():
    if os.environ.get("OPENCLAW_SHELL") == "exec":
        pass  # safe to run from an agent too: submit/retry only
    status = {"at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"), "actions": [], "jobs": {}}
    if (WD / "PAUSE").exists():
        log.info("PAUSE file present; skipping")
        return
    mem = load(WD / "state.json", {}) or {}
    worker_health(status)
    jobs = db_jobs()
    pilot = set(db_jobs(STATE / "production-pilot.sqlite3"))
    now = time.time()
    cands = candidates(jobs)
    # 1) newer versions waiting for submission
    for job, by_v in cands.items():
        stopped = by_v.pop("stopped_v", 0)
        if held(job) or not by_v:
            continue
        top = max(by_v)
        cur = jobs.get(job)
        if cur and (vnum(cur["version"]) >= top or cur["state"] == "ABANDONED"):
            continue
        entry = by_v[top]
        if not cur:
            # Brand-new job never submitted: only the coordinator's own Gate 1 receipt may start it.
            if job in pilot or "test" in job or not Path(WS / "aid-coordinator" / "outbox" /
                                                       f"{job}-{entry['version']}-approval.json").exists():
                continue
        if stopped >= top:
            continue
        if now - entry["mtime"] < SETTLE:
            status["jobs"][job] = f"{entry['version']} handoff fresh (<5 min), waiting"
            continue
        status["jobs"][job] = f"{entry['version']} not in worker (worker has {cur['version'] if cur else 'none'})"
        try_submit(mem, job, entry["version"], entry, jobs, status)
    # 1b) images generated but never submitted (agent stopped after image generation)
    gen = ROOT / "video-factory" / "assets" / "generated"
    for jd in (gen.glob("*") if gen.is_dir() else []):
        job = jd.name
        if held(job) or job.startswith(EXCLUDE_PREFIXES) or job in pilot or "test" in job or "pilot" in job:
            continue
        for vd in jd.glob("v*"):
            imgs = [f for f in vd.glob("*") if f.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")]
            if not imgs or not vnum(vd.name):
                continue
            mt = max(f.stat().st_mtime for f in imgs)
            cur = jobs.get(job)
            if now - mt < SETTLE or now - mt > WINDOW_HOURS * 3600 or (cur and vnum(cur["version"]) >= vnum(vd.name)):
                continue
            if job in cands and vnum(vd.name) in cands[job]:
                continue  # a script/handoff exists -> handled above
            status["jobs"].setdefault(job, f"{vd.name}: {len(imgs)} image(s) generated, not submitted")
            nudge(mem, f"{job}:{vd.name}:images", job, f"ảnh {vd.name} đã tạo xong {int((now-mt)/60)} phút nhưng chưa submit",
                  f"folder={vd}; hãy chạy make_video.py (hoặc submit) ngay, Gate 1 theo quy tắc")
    # 2) jobs already in the worker queue
    jobs = db_jobs()
    for job, d in jobs.items():
        if held(job) or now - d["updated"] > WINDOW_HOURS * 3600:
            continue
        st, step, ver = d["state"], str(d["step"]), d["version"]
        status["jobs"].setdefault(job, f"{ver} {st} {step}")
        if now - d["updated"] < 60:
            continue
        newer = job in cands and any(isinstance(k, int) and k > vnum(ver) for k in cands[job])
        if st == "BLOCKED" and not step.startswith("qa-"):
            key = f"{job}:{ver}"
            r = mem.setdefault("retries", {}).setdefault(key, [])
            if len(r) >= MAX_RETRIES:
                nudge(mem, key + ":retries", job, f"worker lỗi bước {step}, đã retry {MAX_RETRIES} lần",
                      str(d["payload"].get("error"))[:400])
                continue
            if r and now - r[-1] < RETRY_GAP:
                continue
            res = cli("retry", "--job", job)
            r.append(now)
            log.info("RETRY job=%s %s step=%s (#%d) -> %s %s", job, ver, step, len(r), res.get("state"),
                     str(res.get("error") or "")[:200])
            status["actions"].append(f"{job} {ver}: retry #{len(r)} -> {res.get('state')}")
        elif st in ("NEEDS_REVISION", "BLOCKED_QA", "READY_LOCAL_DELIVERY_PENDING") or \
                (st == "BLOCKED" and step.startswith("qa-")):
            if newer:
                continue
            if now - d["updated"] < 6 * 3600:   # only recent work; old finished-with-revision jobs stay quiet
                nudge(mem, f"{job}:{ver}:{st}", job, f"worker trả {st} ở bước {step}",
                      f"error={str(d['payload'].get('error'))[:200]}; qa_report={d['payload'].get('qa_report')}")
        elif st in ("QUEUED", "RUNNING") and now - d["updated"] > 2700:
            log.warning("job=%s %s %s at %s for %d min", job, ver, st, step, (now - d["updated"]) / 60)
    (WD / "state.json").write_text(json.dumps(mem, indent=1), encoding="utf-8")
    (WD / "status.json").write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")
    if status["actions"]:
        log.info("run done: %s", "; ".join(status["actions"]))


if __name__ == "__main__":
    try:
        with file_lock(WD / "watchdog.lock", blocking=False, busy_message="another watchdog run is active"):
            main()
    except ValueError as exc:
        log.info("skip: %s", exc)
    except Exception:
        import traceback
        log.error("crash:\n%s", traceback.format_exc()[-3000:])
