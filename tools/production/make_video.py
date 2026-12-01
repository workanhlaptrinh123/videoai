"""PhongBanAI fast lane (23/11/2026): ONE command after Gate 1 -> finished MP4.

  C:\\PhongBanAI\\.venv\\Scripts\\python.exe C:\\PhongBanAI\\tools\\production\\make_video.py \\
      --script <outbox/job-vN-script.json> [--owner <TelegramId> --message-id <msgId> | --approval <file>] [--pilot]

Input = the script Anh approved at Gate 1: title, caption, scenes of 3-6 s, each scene with voice + text and
ONE visual: "image_prompt" (AI image, gpt-image-2), "pexels_query" (stock) or "image" (existing file).
Steps: generate all AI images in parallel -> assets\\generated\\<job>\\<vN>\\scene-<i>.png -> write the worker
script (same content text, images filled in) -> Gate 1 receipt (fresh owner message, or inherited when the
content is unchanged, or none for --pilot) -> submit -> wait -> print one JSON line with state + MP4 path.
Content text (title/caption/voice/text/overlays) is never changed; the run aborts if it would be.
"""
import argparse
import base64
import concurrent.futures
import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "video-factory" / "scripts"))
from aid_workflow import content_sha256, validate_content  # noqa: E402

PY = str(ROOT / ".venv" / "Scripts" / "python.exe")
CLI = str(HERE / "aid_production.py")
OUTBOX = ROOT / "openclaw" / "workspaces" / "aid-coordinator" / "outbox"
GEN = ROOT / "video-factory" / "assets" / "generated"
LOG = ROOT / "state" / "make-video.log"
IMAGE_URL = "https://codex.anhlaptrinh.vn/v1/images/generations"
IMAGE_MODEL = "cx/gpt-image-2"
AI_CREDIT = "Ảnh minh họa tạo bằng AI, không phản ánh hiện trạng dự án"
STYLE = (" Photorealistic, natural light, real Vietnamese people where relevant, documentary photo style, "
         "vertical 9:16 composition, no text, no logo, no watermark.")


def log(msg):
    line = time.strftime("%Y-%m-%d %H:%M:%S ") + msg
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    print(line, file=sys.stderr, flush=True)


def api_key():
    key = os.environ.get("TOKEN_CODEX_API_KEY")
    if not key and os.name == "nt":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                key = winreg.QueryValueEx(k, "TOKEN_CODEX_API_KEY")[0]
        except OSError:
            key = None
    if not key:
        raise SystemExit(json.dumps({"ok": False, "error": "TOKEN_CODEX_API_KEY not set"}))
    return key


def generate(prompt, dest, key, attempts=3):
    meta = dest.with_suffix(".prompt.json")
    want = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
    if dest.is_file() and meta.is_file() and json.loads(meta.read_text(encoding="utf-8")).get("sha256") == want:
        return {"path": str(dest), "cached": True, "seconds": 0}
    body = json.dumps({"model": IMAGE_MODEL, "prompt": prompt + STYLE, "size": "1024x1536", "n": 1}).encode()
    t0, err = time.time(), None
    for i in range(attempts):
        try:
            req = urllib.request.Request(IMAGE_URL, data=body, headers={
                "Authorization": "Bearer " + key, "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=300) as r:
                data = json.loads(r.read())
            item = data["data"][0]
            raw = base64.b64decode(item["b64_json"]) if item.get("b64_json") else urllib.request.urlopen(item["url"], timeout=120).read()
            if len(raw) < 10000:
                raise ValueError("image too small")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(raw)
            meta.write_text(json.dumps({"sha256": want, "prompt": prompt, "model": IMAGE_MODEL}, ensure_ascii=False), encoding="utf-8")
            return {"path": str(dest), "cached": False, "seconds": round(time.time() - t0, 1)}
        except (urllib.error.URLError, OSError, ValueError, KeyError) as exc:
            err = exc
            if isinstance(exc, urllib.error.HTTPError) and exc.code in (400, 401, 403):
                break
            time.sleep(3 + 5 * i)
    raise RuntimeError(f"image generation failed for {dest.name}: {str(err)[:200]}")


def cli(*args, timeout=1800):
    run = subprocess.run([PY, "-X", "utf8", CLI, *args], capture_output=True, text=True, encoding="utf-8",
                         errors="replace", timeout=timeout, stdin=subprocess.DEVNULL, cwd=str(ROOT))
    out = (run.stdout or "").strip().splitlines()
    try:
        return json.loads(out[-1]) if out else {"ok": False, "error": (run.stderr or "")[-400:]}
    except ValueError:
        return {"ok": False, "error": (out[-1] if out else run.stderr)[-400:]}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--script", required=True, type=Path)
    ap.add_argument("--owner", help="Telegram sender id of Anh's approval message (fresh Gate 1)")
    ap.add_argument("--message-id", help="Telegram message id of Anh's approval")
    ap.add_argument("--approval", type=Path, help="existing approval json (owner_id/message_id are reused)")
    ap.add_argument("--pilot", action="store_true", help="test queue: no Sheet/Drive/Telegram/posting")
    ap.add_argument("--no-wait", action="store_true")
    ap.add_argument("--timeout", type=int, default=1500)
    ap.add_argument("--parallel", type=int, default=6)
    a = ap.parse_args()
    t0 = time.time()
    if not a.script.is_absolute() and not a.script.is_file():
        a.script = OUTBOX.parent / a.script   # "outbox/<job>-<vN>-script.json" from any cwd
    approved = json.loads(a.script.read_text(encoding="utf-8-sig"))
    job, ver = approved.get("job_id"), approved.get("version")
    approved_hash = content_sha256(approved)
    script = json.loads(json.dumps(approved))
    # 1) AI images in parallel
    jobs = []
    for i, sc in enumerate(script.get("scenes") or [], 1):
        prompt = str(sc.get("image_prompt") or "").strip()
        if prompt and not str(sc.get("image") or "").strip():
            jobs.append((i, sc, prompt, GEN / job / ver / f"scene-{i}.png"))
    timings = {}
    if jobs:
        key = api_key()
        t1 = time.time()
        log(f"{job} {ver}: generating {len(jobs)} image(s) in parallel")
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(a.parallel, len(jobs)))) as pool:
            futs = {pool.submit(generate, p, d, key): (i, sc) for i, sc, p, d in jobs}
            for fut in concurrent.futures.as_completed(futs):
                i, sc = futs[fut]
                res = fut.result()
                sc["image"] = res["path"]
                for k in ("pexels_query", "local_footage"):
                    sc.pop(k, None)
                sc.setdefault("image_source", AI_CREDIT)
                log(f"{job} {ver}: scene {i} image {'cached' if res['cached'] else str(res['seconds']) + 's'}")
        timings["images_s"] = round(time.time() - t1, 1)
    for sc in script.get("scenes") or []:
        if str(sc.get("image") or "").strip():
            for k in ("pexels_query", "local_footage"):
                sc.pop(k, None)
            sc.setdefault("image_source", AI_CREDIT)
    if content_sha256(script) != approved_hash:
        raise SystemExit(json.dumps({"ok": False, "error": "content text changed while building; aborted"}))
    v = validate_content(script)
    if not v["ok"]:
        print(json.dumps({"ok": False, "error": "SCRIPT_INVALID", "errors": v["errors"]}, ensure_ascii=False))
        return 1
    # narration fill check: audio-master length follows the speech, so thin narration => shorter video
    warnings = []
    syl = sum(len(str(sc.get("voice") or "").split()) for sc in script.get("scenes") or [])
    dur = float(script.get("duration") or 0)
    if dur and syl / 3.0 < dur * 0.8:
        warnings.append(f"narration {syl} syllables; NamMinh +5% reads ~3 syllables/s so the final video will be ~{syl/3.0:.0f}s (planned {dur:g}s; length follows the voice). For X seconds write ~3*X syllables and plan duration ~1.15*X.")
        log(f"{job} {ver}: WARNING " + warnings[-1])
    # 2) worker script (same content, images filled in)
    out = OUTBOX / f"{job}-{ver}-script.json"
    out.write_text(json.dumps(script, ensure_ascii=False, indent=2), encoding="utf-8")
    args = (["--pilot"] if a.pilot else []) + ["submit", "--script", str(out)]
    # 3) Gate 1
    if not a.pilot:
        owner, msg = a.owner, a.message_id
        if a.approval and a.approval.is_file():
            prev = json.loads(a.approval.read_text(encoding="utf-8-sig"))
            if not prev.get("inherited_from"):
                owner, msg = owner or prev.get("owner_id"), msg or prev.get("message_id")
        if owner and msg:
            apath = OUTBOX / f"{job}-{ver}-approval.json"
            r = cli("approval", "--script", str(out), "--owner", str(owner), "--message-id", str(msg), "--output", str(apath))
            if r.get("ok") is False:
                print(json.dumps({"ok": False, "error": "Gate 1 receipt failed: " + str(r.get("error"))}, ensure_ascii=False))
                return 1
            args += ["--approval", str(apath)]
        # else: submit inherits Gate 1 when content is unchanged from an approved earlier version
    t2 = time.time()
    sub = cli(*args, timeout=300)
    timings["submit_s"] = round(time.time() - t2, 1)
    if sub.get("ok") is False or sub.get("state") not in ("QUEUED", "RUNNING", "READY_FOR_REVIEW"):
        print(json.dumps({"ok": False, "stage": "submit", "error": sub.get("error") or sub, "script": str(out)}, ensure_ascii=False))
        return 1
    log(f"{job} {ver}: submitted ({sub.get('state')}){' autofix=' + str(sub.get('autofix')) if sub.get('autofix') else ''}")
    if a.no_wait:
        print(json.dumps({"ok": True, "job": job, "version": ver, "state": sub.get("state"), "script": str(out),
                          "timings": timings, "warnings": warnings}, ensure_ascii=False))
        return 0
    t3 = time.time()
    pre = ["--pilot"] if a.pilot else []
    retries = 0
    while True:
        res = cli(*(pre + ["wait", "--job", job, "--timeout", str(a.timeout)]), timeout=a.timeout + 120)
        st, step = res.get("state"), str(res.get("step") or "")
        # transient failures (edge-tts NoAudioReceived, ffmpeg hiccup) -> automatic retry, never for QA verdicts
        if st == "BLOCKED" and not step.startswith("qa") and retries < 2:
            retries += 1
            log(f"{job} {ver}: BLOCKED at {step} ({str(res.get('error'))[:160]}); auto-retry {retries}/2")
            time.sleep(10)
            r = cli(*(pre + ["retry", "--job", job]), timeout=120)
            if r.get("ok") is False:
                break
            continue
        break
    timings["auto_retries"] = retries
    timings["worker_s"] = round(time.time() - t3, 1)
    timings["total_s"] = round(time.time() - t0, 1)
    ok = res.get("state") == "READY_FOR_REVIEW"
    result = {"ok": ok, "job": job, "version": ver, "state": res.get("state"), "step": res.get("step"),
              "error": res.get("error"), "video": res.get("video"), "qa_report": res.get("qa_report"),
              "sheet_row": (res.get("sheet_receipt") or {}).get("row"), "timings": timings,
              "worker_steps": res.get("timings"), "warnings": warnings}
    log(f"{job} {ver}: {res.get('state')} in {timings['total_s']}s video={res.get('video')}")
    print(json.dumps(result, ensure_ascii=False))
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
