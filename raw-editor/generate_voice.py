"""Run Piper separately so its native dependencies stay out of the editor."""
import io
import json
import math
from pathlib import Path
import sys
import wave

import pipeline as edit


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


def synthesize(runtime, work, seconds):
    sys.path.insert(0, str(runtime/"voice-deps"))
    from piper import PiperVoice, SynthesisConfig

    voice = PiperVoice.load(str(runtime/"vi_VN-vais1000-medium.onnx"))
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
                voice.synthesize_wav(line, wav, syn_config=SynthesisConfig(length_scale=1))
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
        print(json.dumps(synthesize(Path(sys.argv[1]), Path(sys.argv[2]), float(sys.argv[3]))))
    except (ImportError, OSError, ValueError) as e:
        raise SystemExit(str(e)) from None
