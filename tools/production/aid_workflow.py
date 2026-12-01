"""Small JSON CLI for QA reservations, render gates and technical evidence.

Laptop port 28/10/2026 (C:\\PhongBanAI\\tools\\production): same logic as VPS3; UTF-8 mode on Windows.
"""
import argparse
import hashlib
import json
import math
import re
import subprocess
from pathlib import Path

from workflow import Store, file_hash, digest, render_lock, render_capacity
from process_control import run_owned


def artifact_hash(path):
    """A manifest binds all inputs, not merely their filenames."""
    path = Path(path)
    manifest = json.loads(path.read_text(encoding="utf-8-sig"))
    files = manifest.get("files")
    if not isinstance(files, list) or not files:
        raise ValueError("Manifest requires nonempty files list (script, footage, audio, assets)")
    hashes = []
    for name in files:
        source = Path(name)
        source = source if source.is_absolute() else path.parent / source
        hashes.append([str(source.resolve()), file_hash(source)])
    return digest([manifest, hashes])




def _norm_content_text(value):
    """Stable comparison of owner-facing text; trailing layout whitespace is ignored."""
    if value is None:
        return ""
    return str(value).replace("\r\n", "\n").replace("\r", "\n").strip()


def content_fields(script):
    """Title, caption/hashtags, narration and on-screen copy. Images, sources, rate and layout are ignored."""
    voices, hooks = [], []
    for scene in script.get("scenes") or []:
        if not isinstance(scene, dict):
            continue
        voices.append(_norm_content_text(scene.get("voice") or scene.get("vo") or scene.get("narration")))
        hooks.append(_norm_content_text(scene.get("text") or scene.get("hook")))
    overlays = []
    for item in script.get("persistent_overlays") or []:
        if isinstance(item, dict):
            overlays.append(_norm_content_text(item.get("text")))
        else:
            overlays.append(_norm_content_text(item))
    hashtags = script.get("hashtags")
    if isinstance(hashtags, (list, tuple)):
        hashtag_text = _norm_content_text(" ".join(str(x) for x in hashtags))
    else:
        hashtag_text = _norm_content_text(hashtags)
    return {
        "title": _norm_content_text(script.get("title")),
        "caption": _norm_content_text(script.get("caption")),
        "hashtags": hashtag_text,
        "narration": "\n".join(v for v in voices if v),
        "hooks": "\n".join(h for h in hooks if h),
        "overlay_text": "\n".join(o for o in overlays if o),
    }


def content_sha256(script):
    blob = json.dumps(content_fields(script), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def content_diff(current, previous):
    a, b = content_fields(current), content_fields(previous)
    return {key: {"current": a[key], "previous": b[key]} for key in a if a[key] != b[key]}


def speech_units(text):
    """Rough edge-tts vi-VN syllable estimate: acronyms are spelled, pauses cost ~1."""
    units = 0.0
    for word in text.split():
        core = re.sub(r"[^\w]", "", word)
        units += len(core) if core.isupper() and 2 <= len(core) <= 4 else (1 if core else 0)
    return units + len(re.findall(r"[,;:\u2013\u2014-](?=\s)", text))

def validate_content(data):
    errors, warnings = [], []
    if not isinstance(data, dict):
        return {"ok": False, "errors": ["Script must be a JSON object"], "warnings": []}
    for field in ("job_id", "version", "title", "caption"):
        if not isinstance(data.get(field), str) or not data[field].strip():
            errors.append("Missing text field: " + field)
    if isinstance(data.get("version"), str) and data["version"].strip() and not re.fullmatch(r"v[0-9]{1,3}", data["version"]):
        # Same rule as aid_production.py submit; catch it at content validation, not at submit.
        errors.append('version must be "v1", "v2", ... (got %r)' % data["version"])
    scenes = data.get("scenes", [])
    if not isinstance(scenes, list) or not scenes:
        return {"ok": False, "errors": errors + ["scenes must be a nonempty list"], "warnings": []}
    end = 0
    for i, scene in enumerate(scenes):
        try:
            start, finish = float(scene["start"]), float(scene["end"])
            if not math.isfinite(start + finish) or abs(start - end) > .01 or finish <= start:
                errors.append(f"Scene {i + 1}: invalid/overlapping timing")
            voice = scene["voice"]
            if not isinstance(voice, str) or not voice.strip():
                errors.append(f"Scene {i + 1}: voice required")
            elif speech_units(voice) > (finish - start) * 2.7:
                warnings.append(f"Scene {i + 1}: speech may exceed duration (~{speech_units(voice):.0f} syllables for {finish - start:g}s, budget 2.7/s); shorten voice or lengthen scene before submit")
            if i == 0 and len(scene.get("text", "").split()) > 8:
                warnings.append("First scene text exceeds 8 words; verify readability and framing on the rendered video")
            image = str(scene.get("image") or scene.get("local_image") or "").strip()
            local = str(scene.get("local_footage") or "").strip()
            query = str(scene.get("pexels_query") or "").strip()
            kinds = sum(bool(x) for x in (image, local, query))
            if kinds == 0:
                errors.append(f"Scene {i + 1}: need pexels_query, image, or local_footage")
            elif kinds > 1:
                errors.append(f"Scene {i + 1}: use only one of pexels_query, image, local_footage")
            if image and not str(scene.get("image_source") or "").strip():
                errors.append(f"Scene {i + 1}: custom image requires image_source credit")
            end = finish
        except (KeyError, TypeError, ValueError, AttributeError):
            errors.append(f"Scene {i + 1}: malformed")
    duration = data.get("duration")
    if not isinstance(duration, (int, float)) or not math.isfinite(duration) or abs(duration - end) > .01:
        errors.append("Scene durations must match requested duration")
    return {"ok": not errors, "errors": errors, "warnings": warnings}


def inspect_video(video, seconds, output):
    video, output = Path(video).resolve(), Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    p = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(video)],
                       capture_output=True, text=True, timeout=60, check=True)
    probe = json.loads(p.stdout)
    streams = probe["streams"]
    picture = next((s for s in streams if s["codec_type"] == "video"), {})
    errors = []
    if (picture.get("width"), picture.get("height")) != (1080, 1920):
        errors.append("Expected 1080x1920")
    if not any(s["codec_type"] == "audio" for s in streams):
        errors.append("Missing audio stream")
    duration = float(probe["format"]["duration"])
    if abs(duration - seconds) > .75:
        errors.append(f"Duration {duration:.3f}s differs from {seconds}s")
    decoded = subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", str(video), "-f", "null", "-"],
                             capture_output=True, text=True, timeout=600)
    if decoded.returncode:
        errors.append("Full decode failed")
    result = {"ok": not errors, "sha256": file_hash(video), "errors": errors,
              "duration": duration, "video": str(video)}
    (output / "ffprobe.json").write_text(p.stdout, encoding="utf-8")
    (output / "full-decode-check.txt").write_text(decoded.stderr or "OK", encoding="utf-8")
    (output / "technical.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    (output / "SHA256.txt").write_text(result["sha256"] + "\n", encoding="utf-8")
    return result


def run_render(store, job, manifest_path, arguments):
    with render_lock(job), render_capacity():
        sha = artifact_hash(manifest_path)
        store.require_qa(job, "pre", sha)
        manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8-sig"))
        names = manifest.get("outputs", [])
        if not names or not all(isinstance(p, str) for p in names):
            raise ValueError("Render manifest requires nonempty outputs list")
        outputs = [Path(p) if Path(p).is_absolute() else Path(manifest_path).parent / p for p in names]
        command = digest(arguments)
        old = store.db.execute("SELECT * FROM renders WHERE job=?", (job,)).fetchone()
        if old and old["state"] == "COMPLETE" and old["input_hash"] == sha and old["command_hash"] == command:
            expected = json.loads(old["outputs"])
            if all(p.is_file() and expected.get(str(p.resolve())) == file_hash(p) for p in outputs):
                return {"ok": True, "cached": True, "state": "COMPLETE", "outputs": expected}
        # An explicit invocation can rebuild a failed/interrupted render; uploads never use this path.
        store.db.execute("INSERT INTO renders VALUES (?,?,?,'RUNNING',NULL,NULL) ON CONFLICT(job) DO UPDATE SET "
                         "input_hash=excluded.input_hash,command_hash=excluded.command_hash,state='RUNNING',outputs=NULL,returncode=NULL",
                         (job, sha, command))
        try:
            run = run_owned(arguments, timeout=1800)
            if run.returncode or not all(p.is_file() for p in outputs):
                raise ValueError(f"Render failed or missing outputs (exit {run.returncode})")
            if artifact_hash(manifest_path) != sha:
                raise ValueError("Render inputs changed while rendering; QA required again")
            hashes = {str(p.resolve()): file_hash(p) for p in outputs}
            store.db.execute("UPDATE renders SET state='COMPLETE',outputs=?,returncode=0 WHERE job=?", (json.dumps(hashes), job))
            return {"ok": True, "state": "COMPLETE", "outputs": hashes}
        except BaseException:
            store.db.execute("UPDATE renders SET state='INTERRUPTED_OR_FAILED' WHERE job=?", (job,))
            raise


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--state-db", type=Path, help="Explicit isolated database for production acceptance pilots")
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("qa-begin")
    p.add_argument("--job", required=True)
    p.add_argument("--step", choices=("pre", "post"), required=True)
    p.add_argument("--manifest", required=True)
    p.add_argument("--video")
    p = sub.add_parser("qa-finish")
    p.add_argument("--ticket", required=True)
    p.add_argument("--verdict", choices=("QA_PASS", "NEEDS_REVISION", "TIMEOUT"), required=True)
    p.add_argument("--report", required=True, help="UTF-8 report file")
    p = sub.add_parser("status")
    p.add_argument("--job", required=True)
    p = sub.add_parser("timings")
    p.add_argument("--job", required=True)
    p = sub.add_parser("validate-content")
    p.add_argument("--script", required=True)
    p = sub.add_parser("inspect-video")
    p.add_argument("--video", required=True)
    p.add_argument("--seconds", required=True, type=float)
    p.add_argument("--output", required=True)
    p = sub.add_parser("render")
    p.add_argument("--job", required=True)
    p.add_argument("--manifest", required=True)
    p.add_argument("args", nargs=argparse.REMAINDER)
    a = ap.parse_args()
    store = Store(a.state_db)
    if a.command == "qa-begin":
        if (a.step == "post") != bool(a.video):
            raise ValueError("Only post QA requires --video; both steps require --manifest")
        manifest_hash = artifact_hash(a.manifest)
        if a.step == "post":
            store.require_qa(a.job, "pre", manifest_hash)
        result = store.qa_begin(a.job, a.step, manifest_hash if a.step == "pre" else file_hash(a.video))
        if a.step == "post" and not result.get("cached"):
            manifest = json.loads(Path(a.manifest).read_text(encoding="utf-8-sig"))
            try:
                seconds = float(manifest["duration"])
                if not math.isfinite(seconds) or seconds <= 0:
                    raise ValueError("Positive finite duration required")
                evidence = inspect_video(a.video, seconds, Path(a.video).parent / "qa-technical")
            except (KeyError, ValueError, OSError, subprocess.SubprocessError) as exc:
                evidence = {"ok": False, "errors": [str(exc)]}
            if not evidence["ok"]:
                result = store.qa_finish(result["ticket"], "NEEDS_REVISION", json.dumps(evidence))
            result["technical"] = evidence
    elif a.command == "qa-finish":
        result = store.qa_finish(a.ticket, a.verdict, Path(a.report).read_text(encoding="utf-8"))
    elif a.command == "timings":
        result = {"job": a.job, "stages": [dict(r) for r in store.db.execute("SELECT stage,started,elapsed,status FROM timings WHERE job=? ORDER BY started", (a.job,))]}
    elif a.command == "status":
        try:
            with render_lock(a.job):
                store.db.execute("UPDATE renders SET state='INTERRUPTED_OR_FAILED' WHERE job=? AND state='RUNNING'", (a.job,))
        except ValueError:
            pass
        result = {"steps": [dict(r) for r in store.db.execute("SELECT * FROM qa WHERE job=?", (a.job,))],
                  "renders": [dict(r) for r in store.db.execute("SELECT * FROM renders WHERE job=?", (a.job,))]}
    elif a.command == "validate-content":
        result = validate_content(json.loads(Path(a.script).read_text(encoding="utf-8-sig")))
    elif a.command == "inspect-video":
        result = inspect_video(a.video, a.seconds, a.output)
    else:
        arguments = a.args[1:] if a.args[:1] == ["--"] else a.args
        if not arguments:
            raise ValueError("Render command required after --")
        with store.measure(a.job, "render"):
            result = run_render(store, a.job, a.manifest, arguments)
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result.get("ok", True) else 1


if __name__ == "__main__":
    from winlock import ensure_utf8_mode
    ensure_utf8_mode()
    try:
        raise SystemExit(main())
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        raise SystemExit(1)
