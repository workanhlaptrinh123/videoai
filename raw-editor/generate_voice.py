"""Run Piper separately so its native dependencies stay out of the editor."""
import io
import json
import math
import os
from pathlib import Path
import sys
import wave

import pipeline as edit


MALE_MODEL = "vi_VN-csa-voice-piper-v3-medium.onnx"
VOICES = {
    "female": ("vi_VN-vais1000-medium.onnx", None, 1.0),
    "male": (MALE_MODEL, 2, 1.2),  # Quang Huy, northern Vietnamese
}


def presenter_runtime():
    local = Path(os.environ.get("LOCALAPPDATA", edit.HERE)) / "PhongBanAI" / "presenter-runtime"
    return Path(os.environ.get("PBAI_PRESENTER_RUNTIME") or local).resolve()


def model_path(runtime, gender):
    return runtime / VOICES[gender][0]


def model_ready(runtime, gender):
    model = model_path(runtime, gender)
    return model.is_file() and model.with_suffix(".onnx.json").is_file()


def require_model(runtime, gender):
    if not model_ready(runtime, gender):
        if gender == "male":
            raise ValueError("Máy chưa có giọng nam. Chạy python install_male_voice.py trong raw-editor rồi thử lại.")
        raise ValueError("Máy chưa có giọng nữ Piper. Xem phần cài bộ tạo người dẫn trong README của Raw Editor.")
    return model_path(runtime, gender)


def pause_after(line):
    ending = line.rstrip(' ”’"»)')
    if ending.endswith((".", "!", "?", "…")):
        return .20
    if ending.endswith((";", ":")):
        return .15
    return .09


def fit_timing(speech, requested):
    """Keep articulation near its natural rate; finish when the script does."""
    tail = .28
    speed = max(.88, min(1.20, speech/(requested-tail))) if requested else 1.0
    needed = speech/speed + tail
    seconds = requested if requested and abs(needed-requested) < .001 else math.ceil(needed*25)/25
    if seconds > 60:
        raise ValueError("Lời thoại đọc tự nhiên vượt 60 giây. Anh rút ngắn kịch bản rồi thử lại.")
    return speed, max(4.0, seconds)


def synthesize(runtime, work, seconds, gender="female"):
    model = require_model(runtime, gender)
    sys.path.insert(0, str(runtime/"voice-deps"))
    from piper import PiperVoice, SynthesisConfig

    _, speaker, length_scale = VOICES[gender]
    voice = PiperVoice.load(str(model))
    syn_config = SynthesisConfig(speaker_id=speaker, length_scale=length_scale)
    lines = json.loads((work/"lines.json").read_text(encoding="utf-8"))
    rate = voice.config.sample_rate
    spans = []
    with wave.open(str(work/"voice-raw.wav"), "wb") as dest:
        dest.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        for index, line in enumerate(lines):
            gap = pause_after(lines[index-1]) if index else .06
            dest.writeframes(bytes(round(gap*rate)*2))
            buffer = io.BytesIO()
            with wave.open(buffer, "wb") as wav:
                voice.synthesize_wav(line, wav, syn_config=syn_config)
            buffer.seek(0)
            with wave.open(buffer, "rb") as wav:
                start = dest.tell()
                dest.writeframes(wav.readframes(wav.getnframes()))
                spans.append((start/rate, dest.tell()/rate))
        speech = dest.tell()/rate
    speed, seconds = fit_timing(speech, seconds)
    edit.run([edit.tool("ffmpeg"), "-v", "error", "-nostdin", "-i", str(work/"voice-raw.wav"),
              "-af", f"atempo={speed:.8f},apad", "-t", str(seconds), "-ac", "1", "-ar", "16000",
              "-c:a", "pcm_s16le", str(work/"voice.wav")], timeout=60)
    return {"seconds": seconds, "cuts": [[round(a/speed, 3), round(b/speed, 3)] for a,b in spans]}


if __name__ == "__main__":
    try:
        print(json.dumps(synthesize(Path(sys.argv[1]), Path(sys.argv[2]), float(sys.argv[3]),
                                    sys.argv[4] if len(sys.argv) > 4 else "female")))
    except (ImportError, OSError, ValueError) as e:
        raise SystemExit(str(e)) from None
