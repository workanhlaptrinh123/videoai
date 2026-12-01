"""Prepare a standard reel after script approval: cached Pexels + TTS in parallel.

Laptop port 28/10/2026: edge-tts via pbai_video.synth_with_retry (laptop retry/backoff, IPv4,
SentenceBoundary) instead of one CLI attempt; fallback: Piper vi_VN-vais1000-medium (offline) after edge-tts retries are exhausted.
"""
import os
import argparse
import concurrent.futures
import contextlib
import html
import importlib.metadata
import json
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

from production_cache import Cache, ROOT, copy_asset, sha
from fetch_pexels_video import load_env_api_key, search_pexels_videos

sys.path.insert(0, str(ROOT.parent / "tools" / "production"))
from aid_workflow import validate_content
from workflow import render_lock


def duration(path):
    result = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
                            capture_output=True, text=True, timeout=30, check=True)
    return float(json.loads(result.stdout)["format"]["duration"])


class Metrics:
    def __init__(self):
        self.started = time.perf_counter()
        self.events = []
        self.lock = threading.Lock()

    @contextlib.contextmanager
    def stage(self, name):
        start = time.perf_counter()
        event = {"stage": name, "offset_s": start - self.started, "status": "OK"}
        try:
            yield event
        except BaseException:
            event["status"] = "ERROR"
            raise
        finally:
            event["elapsed_s"] = round(time.perf_counter() - start, 3)
            with self.lock:
                self.events.append(event)

    def save(self, folder):
        result = {"wall_seconds": round(time.perf_counter() - self.started, 3), "events": self.events}
        Path(folder).mkdir(parents=True, exist_ok=True)
        (Path(folder) / "prepare-timing.json").write_text(json.dumps(result, indent=2))
        return result


FFMPEG = Path(r"C:\PhongBanAI\tools\ffmpeg\ffmpeg.exe")
ALLOWED_IMAGE_ROOTS = (
    ROOT.resolve(),
    (ROOT.parent / "openclaw" / "workspaces").resolve(),
    (ROOT.parent / "state").resolve(),
)


def allowed_media(path):
    path = Path(path).expanduser().resolve()
    if not path.is_file():
        raise ValueError("Custom image/footage not found: " + str(path))
    if not any(path == root or path.is_relative_to(root) for root in ALLOWED_IMAGE_ROOTS):
        raise ValueError("Custom image must sit under C:\\PhongBanAI\\video-factory, openclaw\\workspaces, or state")
    return path


def still_from_image(scene, cache):
    """Turn an approved still (article image, attached photo) into a 1080x1920 scene clip."""
    src = allowed_media(scene.get("image") or scene.get("local_image"))
    credit = str(scene.get("image_source") or "").strip()
    if not credit:
        raise ValueError("Custom image requires image_source (credit shown on the video)")
    if src.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
        raise ValueError("image must be .jpg, .jpeg, .png or .webp")
    seconds = float(scene["end"]) - float(scene["start"])

    def build(work):
        out = work / "clip.mp4"
        vf = "scale=1080:1920:force_original_aspect_ratio=increase:flags=bicubic,crop=1080:1920,fps=30,format=yuv420p"
        cmd = [str(FFMPEG), "-nostdin", "-hide_banner", "-v", "error", "-y", "-loop", "1", "-i", str(src),
               "-t", f"{seconds:.3f}", "-vf", vf, "-c:v", "libx264", "-preset", "fast",
               "-crf", "18", "-an", "-movflags", "+faststart", str(out)]
        # Worker runs hidden (pythonw, no console): give ffmpeg an explicit stdin and retry once,
        # so a transient failure does not block the job (20/11/2026: job 03 v2 failed rc!=0, empty stderr).
        for attempt in range(3):
            run = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=180)
            if not run.returncode and out.is_file() and out.stat().st_size > 0:
                break
            time.sleep(2 + attempt * 3)
        if run.returncode or not out.is_file():
            err = (run.stderr or b"").decode("utf-8", "replace")[-300:]
            raise ValueError(f"Failed to build still-image clip (rc={run.returncode}, src={src.name}): " + err)
        return {"duration": duration(out)}

    folder, meta, hit = cache.get("still-image-v1", [sha(src), round(seconds, 3)], build)
    return folder / "clip.mp4", {
        "source_url": "local-image:" + src.name,
        "image": str(src),
        "image_sha256": sha(src),
        "image_source": credit,
        "author": {"name": credit},
        "rights": "CREDITED",
        "planned_trim_seconds": seconds,
        "ffprobe": {"format": {"duration": meta["duration"]}},
    }, hit


def footage(scene, cache, key):
    if str(scene.get("image") or scene.get("local_image") or "").strip():
        return still_from_image(scene, cache)
    if scene.get("local_footage"):
        local = Path(scene["local_footage"]).resolve()
        allowed = (ROOT / "assets" / "cat-tuong-20261114").resolve()
        if not local.is_relative_to(allowed) or not local.is_file():
            raise ValueError("Local graphic asset missing or outside approved asset directory")
        actual = duration(local)
        seconds = float(scene["end"]) - float(scene["start"])
        if actual + .05 < seconds:
            raise ValueError("Local graphic asset shorter than planned scene")
        return local, {"source_url": "local-original-graphic:" + local.name,
                       "author": {"name": "PhongBanAI original graphics"},
                       "rights": "ORIGINAL", "sha256": sha(local),
                       "planned_trim_seconds": seconds,
                       "ffprobe": {"format": {"duration": actual}}}, False
    query = scene.get("pexels_query", "").strip()
    if not query:
        raise ValueError("Each scene needs pexels_query")
    seconds = float(scene["end"]) - float(scene["start"])
    def search(work):
        result = search_pexels_videos(key, query, "portrait", per_page=10)
        if not result or not result.get("videos"):
            raise ValueError("No Pexels results: " + query)
        (work / "search.json").write_text(json.dumps(result))
        return {}
    found, _, _ = cache.get("pexels-search-v1", query, search, ttl=86400)
    videos = json.loads((found / "search.json").read_text())["videos"]
    videos = [v for v in videos if float(v.get("duration", 0)) >= seconds]
    if scene.get("pexels_id"):
        videos = [v for v in videos if str(v["id"]) == str(scene["pexels_id"])]
    if not videos:
        raise ValueError("No sufficiently long matching Pexels clip; revise query")
    video = videos[0]
    files = [f for f in video["video_files"] if f.get("file_type") == "video/mp4" and f.get("width") and f.get("height")]
    if not files:
        raise ValueError("Pexels returned no MP4")
    # Prefer the closest adequate HD file, rather than automatically downloading 4K.
    files.sort(key=lambda f: (f["width"] < 1080 or f["height"] < 1920, abs(f["width"] * f["height"] - 1080 * 1920)))
    chosen = files[0]
    def download(work):
        request = urllib.request.Request(chosen["link"], headers={"User-Agent": "PhongBanAI/1.0"})
        with urllib.request.urlopen(request, timeout=90) as response, (work / "clip.mp4").open("wb") as stream:
            shutil.copyfileobj(response, stream)
        actual = duration(work / "clip.mp4")
        if actual + .05 < seconds:
            raise ValueError("Downloaded footage shorter than requested scene")
        return {"duration": actual}
    folder, meta, hit = cache.get("pexels-file-v1", [video["id"], chosen["id"]], download)
    if meta["duration"] + .05 < seconds:
        raise ValueError("Cached clip shorter than requested scene")
    return folder / "clip.mp4", {"pexels_id": video["id"], "source_url": video["url"],
            "author": video.get("user", {}), "planned_trim_seconds": seconds,
            "ffprobe": {"format": {"duration": meta["duration"]}}}, hit


TTS_FALLBACK_ENGINES = ("piper", "gtts", "espeak-ng")  # laptop 28/10: Piper vi_VN-vais1000-medium offline first (same as VPS3); gtts/espeak-ng not installed
EDGE_TTS_ATTEMPTS = 5
TTS_MAX_TEMPO = 1.15
TTS_LEAD_S, TTS_TAIL_S = 0.10, 0.05
PIPER_MODEL = ROOT / "models/piper/vi_VN-vais1000-medium.onnx"
TTS_FORCE_FILE = ROOT.parent / "state" / "tts-force-fallback.json"  # tests only: {"jobs": [...], "engine": "piper"}


PRONUNCIATION_FILE = ROOT / "config/pronunciation.json"


def load_pronunciation(path=None):
    data = json.loads(Path(path or PRONUNCIATION_FILE).read_text(encoding="utf-8"))
    rules = sorted(data["rules"], key=lambda r: -len(r["written"]))  # longest first: "A.I." before "AI"
    return data["version"], [(r["written"], r["spoken"]) for r in rules]


def spoken_text(text, rules=None):
    """Owner rule 2026-10-28: 'AI' is always read 'ây ai'. Returns (spoken, spans); the
    approved/display text is never modified. spans = [(orig_start, orig_end, spk_start, spk_end)]."""
    if rules is None:
        rules = load_pronunciation()[1]
    if not rules:
        return text, []
    pattern = re.compile("|".join(rf"(?<![\w.]){re.escape(w)}(?!\w)" for w, _ in rules))
    lookup = dict(rules)
    out, spans, last, pos = [], [], 0, 0
    for m in pattern.finditer(text):
        out.append(text[last:m.start()]); pos += m.start() - last
        spoken = lookup[m.group(0)]
        spans.append((m.start(), m.end(), pos, pos + len(spoken)))
        out.append(spoken); pos += len(spoken); last = m.end()
    out.append(text[last:])
    return "".join(out), spans


def display_from_spoken(original, spoken, spans, fragment, cursor=0):
    """Map an edge-tts subtitle cue (spoken text) back to the original written text."""
    at = spoken.find(fragment, cursor)
    if at < 0:
        restored = fragment
        for o0, o1, s0, s1 in spans:
            restored = restored.replace(spoken[s0:s1], original[o0:o1], 1)
        return restored, cursor
    end = at + len(fragment)
    def to_orig(p, is_end):
        delta = 0
        for o0, o1, s0, s1 in spans:
            if s0 <= p < s1 or (is_end and s0 < p <= s1):
                return o1 if is_end else o0
            if p >= s1:
                delta = o1 - s1
        return p + delta
    return original[to_orig(at, False):to_orig(end, True)], end


def restore_srt(path, original, spoken, spans):
    if not spans:
        return
    blocks, cursor = [], 0
    for block in re.split(r"\n\s*\n", Path(path).read_text(encoding="utf-8-sig").strip()):
        lines = block.splitlines()
        if len(lines) >= 3 and " --> " in lines[1]:
            shown, cursor = display_from_spoken(original, spoken, spans, " ".join(lines[2:]).strip(), cursor)
            lines = lines[:2] + [shown]
        blocks.append("\n".join(lines))
    Path(path).write_text("\n\n".join(blocks) + "\n", encoding="utf-8")


def _edge_tts(text, name, rate, work, spoken=None, spans=()):
    """Exactly ONE edge-tts attempt (owner rule 2026-10-28); any failure -> Python fallback.
    `spoken` (pronunciation-mapped) is what edge reads; the SRT is restored to `text`."""
    (work / "text.txt").write_text(spoken or text, encoding="utf-8")
    # Laptop: edge-tts NoAudioReceived/1006 are transient here; reuse pbai_video's retry with backoff.
    import pbai_video
    attempts = []
    try:
        audio, srt = pbai_video.synth_with_retry(spoken or text, name, rate, EDGE_TTS_ATTEMPTS, attempts)
    except Exception as exc:
        raise ValueError("edge-tts: " + str(exc)[-220:]) from exc
    (work / "voice.mp3").write_bytes(audio)
    (work / "voice.srt").write_text(srt, encoding="utf-8")
    (work / "attempts.json").write_text(json.dumps(attempts), encoding="utf-8")
    mp3 = work / "voice.mp3"
    if not mp3.is_file() or mp3.stat().st_size == 0:
        raise ValueError("edge-tts: empty voice.mp3")
    try:
        seconds = duration(mp3)
    except (subprocess.SubprocessError, ValueError, KeyError) as exc:
        raise ValueError("edge-tts: invalid voice.mp3") from exc
    if seconds <= 0.2:
        raise ValueError("edge-tts: invalid voice.mp3")
    restore_srt(work / "voice.srt", text, spoken or text, list(spans))
    return {"duration": seconds, "voice": name, "rate": rate, "engine": "edge-tts", "tts_engine": "edge-tts"}


def _speech_weight(sentence):
    return sum(len(w) if w.isupper() and 2 <= len(w) <= 4 else 1
               for w in (re.sub(r"[^\w]", "", x) for x in sentence.split()) if w) or 1


def _srt_time(t):
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def fallback_srt(text, speech_start, speech_end):
    """Sentence cues (like edge-tts) spread over the measured speech span by syllables."""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?\u2026])\s+", text.strip()) if s.strip()] or [text.strip()]
    weights = [_speech_weight(s) for s in sentences]
    total, cursor, blocks = sum(weights), speech_start, []
    for i, (sentence, weight) in enumerate(zip(sentences, weights), 1):
        end = speech_end if i == len(sentences) else cursor + (speech_end - speech_start) * weight / total
        blocks.append(f"{i}\n{_srt_time(cursor)} --> {_srt_time(end)}\n{sentence}\n")
        cursor = end
    return "\n".join(blocks)


def _raw_fallback(engine, text, raw):
    if engine == "gtts":
        from gtts import gTTS
        mp3 = raw.with_suffix(".mp3")
        gTTS(text, lang="vi").save(str(mp3))
        return mp3, "gtts:vi", importlib.metadata.version("gTTS")
    if engine == "piper":
        import wave
        from piper import PiperVoice
        if not PIPER_MODEL.is_file():
            raise ValueError("piper model missing: " + str(PIPER_MODEL))
        with wave.open(str(raw), "wb") as out:
            PiperVoice.load(str(PIPER_MODEL)).synthesize_wav(text, out)
        return raw, "piper:" + PIPER_MODEL.stem, importlib.metadata.version("piper-tts")
    binary = shutil.which("espeak-ng")
    if not binary:
        raise ValueError("espeak-ng not installed")
    subprocess.run([binary, "-v", "vi", "-w", str(raw), text], capture_output=True, timeout=60, check=True)
    return raw, "espeak-ng:vi", "system"


def _fallback_tts(engine, text, scene_len, reason, work, spoken=None):
    """Same approved text -> trimmed, 24 kHz mono 48 kb/s mp3 + sentence SRT, fitted to the scene."""
    source, voice_id, version = _raw_fallback(engine, spoken or text, work / "raw.wav")
    trim = ("silenceremove=start_periods=1:start_threshold=-50dB,areverse,"
            "silenceremove=start_periods=1:start_threshold=-50dB,areverse")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(source), "-af", trim, "-ar", "24000", "-ac", "1",
                    str(work / "trim.wav")], capture_output=True, timeout=60, check=True)
    speech = duration(work / "trim.wav")
    budget = scene_len - TTS_LEAD_S - TTS_TAIL_S
    tempo = 1.0
    if speech > budget:
        tempo = speech / budget
        if tempo > TTS_MAX_TEMPO:
            raise ValueError(f"{engine} speech {speech:.2f}s needs {tempo:.2f}x > {TTS_MAX_TEMPO}x for {scene_len:g}s scene; adjust approved timing/text, do not truncate")
        speech /= tempo
    chain = (f"atempo={tempo:.4f}," if tempo > 1 else "") + f"adelay={int(TTS_LEAD_S * 1000)}:all=1,apad=pad_dur={TTS_TAIL_S}"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(work / "trim.wav"), "-af", chain, "-ar", "24000", "-ac", "1",
                    "-c:a", "libmp3lame", "-b:a", "48k", str(work / "voice.mp3")], capture_output=True, timeout=60, check=True)
    for tmp in ("raw.wav", "raw.mp3", "trim.wav"):
        (work / tmp).unlink(missing_ok=True)
    seconds = duration(work / "voice.mp3")
    (work / "voice.srt").write_text(fallback_srt(text, TTS_LEAD_S, min(seconds, TTS_LEAD_S + speech)), encoding="utf-8")
    return {"duration": seconds, "voice": voice_id, "rate": f"atempo {tempo:.3f}", "engine": engine,
            "tts_engine": engine, "engine_version": version, "tempo": round(tempo, 4), "fallback": True,
            "fallback_reason": reason, "subtitle_timing": "estimated: sentence cues spread by syllables over trimmed speech"}


def forced_fallback(job_id):
    """Test hook: env PHONGBANAI_TTS_FORCE_FALLBACK, or the job_id listed in state/tts-force-fallback.json."""
    forced = os.environ.get("PHONGBANAI_TTS_FORCE_FALLBACK", "").strip()
    if forced or not job_id or not TTS_FORCE_FILE.is_file():
        return forced
    try:
        cfg = json.loads(TTS_FORCE_FILE.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return ""
    return (cfg.get("engine") or "1") if job_id in cfg.get("jobs", []) else ""


def voice(scene, cache, name, rate, job_id=None):
    text = scene["voice"]
    scene_len = scene["end"] - scene["start"]
    pron_version, rules = load_pronunciation()
    spoken, spans = spoken_text(text, rules)
    pron = {"pronunciation": pron_version}
    if spoken != text:
        pron["spoken_text"] = spoken
    forced = forced_fallback(job_id)  # tests only
    errors = []
    if forced:
        errors.append("edge-tts skipped: forced fallback test (" + forced + ")")
    else:
        try:
            folder, meta, hit = cache.get("tts-v1", [text, name, rate, importlib.metadata.version("edge-tts"), pron_version, spoken],
                                          lambda work: dict(_edge_tts(text, name, rate, work, spoken, spans), **pron))
        except Exception as exc:  # one attempt only, then Python TTS
            errors.append(str(exc)[:240])
        else:
            if meta["duration"] > scene_len + .05:
                raise ValueError(f"Speech duration {meta['duration']:.2f}s exceeds scene; adjust approved timing/text, do not truncate")
            return folder, meta, hit
    engines = TTS_FALLBACK_ENGINES
    if forced in TTS_FALLBACK_ENGINES:
        engines = engines[engines.index(forced):]
    for engine in engines:
        try:
            folder, meta, hit = cache.get(f"tts-fallback-{engine}-v1", [text, round(scene_len, 3), pron_version, spoken],
                                          lambda work, e=engine: dict(_fallback_tts(e, text, scene_len, "; ".join(errors), work, spoken), **pron))
        except Exception as exc:
            errors.append(f"{engine}: {str(exc)[:200]}")
            continue
        if meta["duration"] > scene_len + .05:
            raise ValueError(f"Speech duration {meta['duration']:.2f}s exceeds scene; adjust approved timing/text, do not truncate")
        print(f"[tts] fallback engine={engine} tempo={meta.get('tempo')} text={text!r} reason={'; '.join(errors)[:200]}",
              file=sys.stderr, flush=True)
        return folder, meta, hit
    fit = " (no engine fits the scene; adjust approved timing/text, do not truncate)" if any("do not truncate" in e for e in errors) else ""
    raise ValueError("TTS failed on every engine" + fit + ": " + " | ".join(errors)[-400:])


def captions(path):
    def seconds(s):
        h, m, sec = s.replace(",", ".").split(":")
        return int(h) * 3600 + int(m) * 60 + float(sec)
    result = []
    for block in re.split(r"\n\s*\n", Path(path).read_text(encoding="utf-8-sig").strip()):
        lines = block.splitlines()
        if len(lines) >= 3 and " --> " in lines[1]:
            start, end = lines[1].split(" --> ")
            result.append((seconds(start), seconds(end), " ".join(lines[2:])))
    if not result:
        raise ValueError("TTS has no subtitle timestamps")
    # Edge TTS can overlap adjacent sentence cues by 50 ms. Normalize only this
    # small display overlap; preserve source audio and reject ambiguous timing.
    for i in range(len(result)-1):
        start, end, text = result[i]
        next_start = result[i+1][0]
        if end > next_start:
            if end-next_start > .12 or next_start <= start:
                raise ValueError('Subtitle overlap exceeds safe sentence-boundary tolerance')
            result[i] = (start, next_start, text)
    return result


def composition(script, folder, sources, receipts):
    assets = ROOT / "assets"
    branding = json.loads((ROOT / "branding/default-logo.json").read_text())
    logo = ROOT / branding["asset"]
    if branding.get("enabled", True) and sha(logo) != branding["asset_sha256"]:
        raise ValueError("Default branding logo hash mismatch")
    for source, name in [(logo, "logo.png"),
                         (assets / "fonts/BeVietnamPro-Regular.ttf", "regular.ttf"),
                         (assets / "fonts/BeVietnamPro-Bold.ttf", "bold.ttf"),
                         (ROOT / "templates/fast-reel/gsap.min.js", "gsap.min.js")]:
        if name != "logo.png" or branding.get("enabled", True):
            copy_asset(source, folder / "assets" / name)
    parts = []
    for i, scene in enumerate(script["scenes"], 1):
        start, length = scene["start"], scene["end"] - scene["start"]
        parts.append(f'<video id="video{i}" class="clip background" muted playsinline src="input/scene-{i}.mp4" data-start="{start}" data-duration="{length}" data-media-start="0" data-track-index="0" data-volume="0"></video>')
        if script.get('audio_mode') == 'audio-master-v1':
            if i == 1:
                parts.append(f'<audio id="audio-master" class="clip" src="input/voice-master.mp3" data-start="0" data-duration="{script["duration"]}" data-track-index="1"></audio>')
        else:
            parts.append(f'<audio id="audio{i}" class="clip" src="input/voice-{i}.mp3" data-start="{start}" data-duration="{receipts[i-1]["duration"]}" data-track-index="1"></audio>')
        credit = str(scene.get("image_source") or (sources[i - 1].get("image_source") if sources else "") or "").strip()
        if credit and scene.get("show_image_credit", False):
            parts.append(f'<div id="credit{i}" class="clip image-credit" data-start="{start}" data-duration="{length}" data-track-index="6">{html.escape("Nguồn: " + credit)}</div>')
        if i == 1:
            parts.append(f'<h1 id="hook" class="clip" data-start="0" data-duration="{min(3,length)}" data-track-index="3">{html.escape(scene.get("text", ""))}</h1>')
        for k, (a, b, text) in enumerate(captions(folder / "input" / f"voice-{i}.srt")):
            # Preserve an approved opening quote omitted from the first TTS cue.
            approved = scene.get("voice", "").lstrip()
            if k == 0 and approved.startswith("\u201c" + text) and not text.startswith("\u201c"):
                text = "\u201c" + text
            if b > length + .05 or a < 0 or b <= a:
                raise ValueError("Subtitle outside scene bounds")
            parts.append(f'<div id="sub{i}-{k}" class="clip subtitle" data-start="{start+a}" data-duration="{b-a}" data-track-index="4">{html.escape(text)}</div>')
    # Explicitly requested technical overlays; keep source text verbatim.
    for oi, overlay in enumerate(script.get('persistent_overlays', [])):
        label = html.escape(overlay['text'])
        top = int(overlay.get('top', 150 + oi * 165))
        parts.append(f'<div id="info-overlay-{oi}" class="clip" data-start="0" data-duration="{script["duration"]}" data-track-index="{30+oi}" style="position:absolute;top:{top}px;left:70px;width:940px;padding:22px;background:rgba(0,0,0,.78);color:white;font-size:34px;text-align:center;white-space:pre-line;z-index:{30+oi}">{label}</div>')
    template = (ROOT / "templates/fast-reel/index.template.html").read_text()
    rendered = template.replace("__DURATION__", str(script["duration"])).replace("__CLIPS__", "\n".join(parts))
    if not branding.get("enabled", True):
        rendered = re.sub(r'<img id="logo"[^>]*>', "", rendered)
    (folder / "index.html").write_text(rendered, encoding="utf-8")
    copy_asset(ROOT / "templates/fast-reel/styles.css", folder / "styles.css")
    placement = branding["placement"]
    with (folder / "styles.css").open("a") as css:
        css.write("\n.logo{left:%spx;top:%spx;width:%spx;height:auto;object-fit:contain}\n" %
                  (placement["left_px"], placement["top_px"], placement["width_px"]))
        css.write("\n.image-credit{position:absolute;left:80px;right:80px;bottom:80px;margin:0;font-size:28px;"
                  "line-height:1.35;font-weight:400;text-align:center;color:#fff;"
                  "text-shadow:0 2px 8px rgba(0,0,0,.85);z-index:6;opacity:.92}\n")
    copy_asset(ROOT / "package.json", folder / "package.json")


def prepare(script_path, workers=3):
    data = json.loads(Path(script_path).read_text(encoding="utf-8-sig"))
    with render_lock(data.get("job_id", "")):
        return _prepare(script_path, workers)


def _prepare(script_path, workers=3):
    script = json.loads(Path(script_path).read_text(encoding="utf-8-sig"))
    validation = validate_content(script)
    if not validation["ok"]:
        raise ValueError(json.dumps(validation))
    if not re.fullmatch(r"[a-z0-9-]{1,80}", script["job_id"]) or not re.fullmatch(r"v\d{1,3}", script["version"]):
        raise ValueError("Invalid job_id/version")
    folder = ROOT / "workspaces" / (script["job_id"] + "-" + script["version"])
    output = ROOT / "output" / folder.name
    folder.mkdir(parents=True, exist_ok=True)
    output.mkdir(parents=True, exist_ok=True)
    (folder / "prep-state.json").write_text(json.dumps({"state": "PREPARING"}))
    cache, metrics = Cache(), Metrics()
    master = script.get('audio_mode') == 'audio-master-v1'
    # Explicit pilot-only opt-in; live submit rejects this mode until parent rollout.
    if master:
        from audio_master import prepare_master
        with metrics.stage('tts-master'):
            script, master_receipts = prepare_master(script, cache, folder, output)
    needs_pexels = any(str(s.get("pexels_query") or "").strip() for s in script["scenes"])
    key = load_env_api_key(ROOT / ".env") if needs_pexels else ""
    if needs_pexels and not key:
        raise ValueError("Pexels key missing")
    def task(kind, i, scene):
        with metrics.stage(f"{kind}-{i}") as event:
            if kind == "footage":
                path, meta, hit = footage(scene, cache, key)
                dest = folder / "input" / f"scene-{i}.mp4"
                copy_asset(path, dest)
                meta.update(scene=i, file_path=str(dest))
            else:
                path, meta, hit = voice(scene, cache, script.get("voice", "vi-VN-NamMinhNeural"), script.get("rate", "+5%"), script.get("job_id"))
                for ext in ("mp3", "srt"):
                    copy_asset(path / ("voice." + ext), folder / "input" / f"voice-{i}.{ext}")
                meta = dict(meta, scene=i)
                event["tts_engine"] = meta.get("tts_engine", meta.get("engine", "edge-tts"))
            event["cache_hit"] = hit
            return meta
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(workers, 4))) as pool:
            futures = {(kind, i): pool.submit(task, kind, i, scene)
                       for i, scene in enumerate(script["scenes"], 1) for kind in (("footage",) if master else ("footage", "tts"))}
            results = {key: future.result() for key, future in futures.items()}
        sources = [results["footage", i] for i in range(1, len(script["scenes"]) + 1)]
        receipts = master_receipts if master else [results["tts", i] for i in range(1, len(script["scenes"]) + 1)]
        source_file = output / "pexels-sources.json"
        source_file.write_text(json.dumps({"job_id": script["job_id"], "version": script["version"], "candidates": sources}))
        with metrics.stage("review-frames"):
            if any(c.get("pexels_id") for c in sources):
                subprocess.run([sys.executable, str(ROOT / "scripts/pexels_review_frames_v2.py"), "--manifest", str(source_file),
                                "--job-id", script["job_id"], "--version", script["version"]], capture_output=True, text=True, timeout=180, check=True)
        with metrics.stage("composition"):
            composition(script, folder, sources, receipts)
        # Caption/title are publication metadata; they do not force a media rebuild.
        (folder / "visual-script.json").write_text(json.dumps({"duration": script["duration"], "scenes": script["scenes"]}, ensure_ascii=False))
        (output / "tts-receipt.json").write_text(json.dumps(receipts, indent=2))
        (output / "transcript.txt").write_text("\n".join(s["voice"] for s in script["scenes"]), encoding="utf-8")
        (folder / "prep-state.json").write_text(json.dumps({"state": "READY"}))
        names = ["index.html", "styles.css", "package.json", "visual-script.json", "prep-state.json",
                 "assets/logo.png", "assets/regular.ttf", "assets/bold.ttf", "assets/gsap.min.js"]
        if not json.loads((ROOT / "branding/default-logo.json").read_text()).get("enabled", True):
            names.remove("assets/logo.png")
        names += [f"input/{kind}-{i}.{ext}" for i in range(1, len(sources) + 1)
                  for kind, ext in ((("scene", "mp4"), ("voice", "srt")) if master else (("scene", "mp4"), ("voice", "mp3"), ("voice", "srt")))]
        if master:
            names += ['input/voice-master.mp3', 'input/voice-master.srt', 'effective-script.json']
        manifest = {"duration": script["duration"], "files": [str(folder / name) for name in names]
                    + [str(ROOT / "scripts/render_reel.py"), str(ROOT / "render-profile.json"),
                       str(ROOT / "branding/default-logo.json")],
                    "outputs": [str(output / "final.mp4")]}
        if master:
            manifest['audio_mode'] = 'audio-master-v1'
            manifest['files'] += [str(output / 'audio-master-receipt.json'), str(ROOT / 'scripts/audio_master.py'),
                                  str(Path(script_path).resolve())]
        (output / "qa-manifest.json").write_text(json.dumps(manifest, indent=2))
        return {"ok": True, "workspace": str(folder), "qa_manifest": str(output / "qa-manifest.json"),
                "sources": str(source_file), "timing": metrics.save(output)}
    finally:
        metrics.save(output)


if __name__ == "__main__":
    from winlock import ensure_utf8_mode
    ensure_utf8_mode()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--script", required=True)
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()
    print(json.dumps(prepare(args.script, args.workers), ensure_ascii=False))
