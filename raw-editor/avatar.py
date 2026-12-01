"""Optional HeyGen photo animation. Editing and rendering stay local."""
import base64
import binascii
import json
import os
from pathlib import Path
import re
import tempfile
import time
import wave
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen

import pipeline as edit


MODEL = "heygen-avatar-6"
API = "https://api.heygen.com/v3"
FILE_LIMIT = 8 * 1024**2
BODY_LIMIT = 23 * 1024**2
MOTION = {
    "product": "Face the camera and smile. At the main point use one small, open-palm gesture. Keep hands in frame, with natural fingers. Fixed camera.",
    "property": "Sound like a calm property guide. Nod at the greeting and make a gentle sideways open-hand gesture as if presenting a space. Fixed camera.",
    "food": "Greet the viewer with a warm smile and a brief, relaxed open-hand invitation. Return hands to rest. Fixed camera.",
    "service": "Maintain friendly eye contact. Use one modest hand gesture for emphasis, with relaxed shoulders. Do not move the camera.",
    "tech": "Speak like a friendly instructor. Nod once and use one small, open-palm gesture to emphasize the main point. Maintain eye contact and a fixed camera.",
}


def key():
    value = os.environ.get("HEYGEN_API_KEY", "").strip()
    if not value:
        config = edit.HERE / ".env"
        if config.is_file():
            for line in config.read_text(encoding="utf-8-sig").splitlines():
                name, sep, content = line.partition("=")
                if sep and name.strip() == "HEYGEN_API_KEY":
                    value = content.strip().strip('"').strip("'")
                    break
    if not value or value == "your_key_here":
        raise ValueError("Chưa có khóa HeyGen. Thêm HEYGEN_API_KEY vào raw-editor/.env rồi thử lại.")
    return value


def decode(value):
    error = "Ảnh và giọng đọc phải là tệp hợp lệ, mỗi tệp tối đa 8 MB."
    if not isinstance(value, str) or not value or len(value) > 4 * ((FILE_LIMIT + 2) // 3):
        raise ValueError(error)
    try:
        data = base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error):
        raise ValueError(error) from None
    if not 0 < len(data) <= FILE_LIMIT:
        raise ValueError(error)
    return data


def inputs(body):
    if body.get("consent") is not True:
        raise ValueError("Cần xác nhận quyền sử dụng ảnh và đồng ý gửi ảnh, giọng đọc tới HeyGen.")
    secret = key()
    industry = body.get("industry")
    if not isinstance(industry, str) or industry not in MOTION:
        raise ValueError("Chọn một phong cách người dẫn.")
    motion = edit.clean_text(body.get("motion", ""), 600)
    return secret, decode(body.get("image")), decode(body.get("audio")), motion or MOTION[industry]


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def call(path, secret, payload=None):
    request = Request(API + path, data=None if payload is None else json.dumps(payload).encode("utf-8"),
                      headers={"x-api-key": secret, "Content-Type": "application/json"})
    try:
        with build_opener(NoRedirect).open(request, timeout=120) as response:
            obj = json.load(response)
    except HTTPError as e:
        if e.code in (401, 403):
            raise ValueError("HeyGen từ chối khóa hoặc tài khoản chưa có quyền gọi model Avatar 6.") from None
        if e.code == 402:
            raise ValueError("Tài khoản HeyGen không đủ API credit.") from None
        raise ValueError(f"HeyGen trả lỗi HTTP {e.code}. Kiểm tra ảnh, âm thanh và gói API.") from None
    except (URLError, TimeoutError, ValueError):
        raise ValueError("Không nhận được phản hồi hợp lệ từ HeyGen. Kiểm tra kết nối trước khi gửi lại.") from None
    if not isinstance(obj, dict) or not isinstance(obj.get("data"), dict):
        raise ValueError("HeyGen không trả dữ liệu tạo video.")
    return obj["data"]


def inline(file, mime):
    return {"type": "base64", "media_type": mime, "data": base64.b64encode(file.read_bytes()).decode("ascii")}


def fetch_clip(url, dst):
    parsed = urlsplit(url) if isinstance(url, str) else None
    if not parsed or parsed.scheme != "https" or not parsed.netloc:
        raise ValueError("HeyGen không trả liên kết MP4 hợp lệ.")
    try:
        with urlopen(url, timeout=120) as reply, dst.open("wb") as out:
            if urlsplit(reply.geturl()).scheme != "https":
                raise ValueError("Liên kết MP4 phải dùng HTTPS.")
            limit = 256 * 1024**2
            while chunk := reply.read(1024**2):
                limit -= len(chunk)
                if limit < 0:
                    raise ValueError("Video người dẫn vượt quá 256 MB.")
                out.write(chunk)
    except (URLError, TimeoutError):
        raise ValueError("Chưa tải được video người dẫn từ HeyGen.") from None


def generate(d, secret, photo, voice, motion):
    p = edit.load(d)
    if len(p["assets"]) >= 40:
        raise ValueError("Dự án đã có 40 tệp. Tạo dự án mới để thêm người dẫn.")
    with tempfile.TemporaryDirectory(prefix="avatar-", dir=d) as temp:
        temp = Path(temp)
        src, mic = temp/"photo.in", temp/"voice.in"
        img, wav, result = temp/"photo.jpg", temp/"voice.wav", temp/"avatar.mp4"
        src.write_bytes(photo)
        mic.write_bytes(voice)
        ff = [edit.tool("ffmpeg"), "-v", "error", "-nostdin", "-protocol_whitelist", "file"]
        # Accept plain PNG/JPEG images and supported local audio only.
        codec = "png" if photo.startswith(b"\x89PNG\r\n\x1a\n") else "mjpeg" if photo.startswith(b"\xff\xd8\xff") else None
        if not codec or not (voice.startswith(b"ID3") or voice[:4] == b"RIFF" and voice[8:12] == b"WAVE"
                             or len(voice) > 1 and voice[0] == 255 and voice[1] & 224 == 224):
            raise ValueError("Chọn ảnh PNG/JPG và giọng đọc WAV/MP3.")
        edit.run([*ff, "-f", "image2", "-c:v", codec, "-i", str(src), "-frames:v", "1",
                  "-vf", "scale=w='min(1440,iw)':h=-2", "-update", "1", str(img)], timeout=60)
        limit = min(60, p["source"]["duration"])
        edit.run([*ff, "-i", str(mic), "-vn", "-map", "0:a:0", "-t", str(limit + .2),
                  "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le", str(wav)], timeout=60)
        with wave.open(str(wav), "rb") as f:
            duration = f.getnframes() / f.getframerate()
        if not .5 <= duration <= limit + .03:
            raise ValueError(f"Giọng đọc phải từ 0,5 đến {limit:g} giây và vừa thời lượng dự án.")
        created = call("/models/avatars", secret, {
            "model": MODEL, "reference_images": [inline(img, "image/jpeg")],
            "audio": inline(wav, "audio/wav"), "resolution": "1080p", "motion_prompt": motion,
        })
        vid = created.get("video_id")
        if not isinstance(vid, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", vid):
            raise ValueError("HeyGen không trả mã video hợp lệ.")
        deadline = time.monotonic() + 25 * 60
        while time.monotonic() < deadline:
            state = call("/models/videos/" + vid, secret)
            if state.get("status") == "completed":
                fetch_clip(state.get("video_url"), result)
                _, _, audio = edit.probe(result)
                if not audio:
                    raise ValueError("HeyGen đã trả video nhưng không có giọng đọc.")
                break
            if state.get("status") in ("failed", "cancelled"):
                raise ValueError(f"HeyGen không tạo được video. Mã tác vụ: {vid}")
            time.sleep(6)
        else:
            raise ValueError(f"HeyGen chưa xong. Kiểm tra thư viện HeyGen trước khi tạo lại. Mã: {vid}")
        asset = edit.add_asset(d, result, "Người dẫn AI · HeyGen Avatar 6", ".mp4", presenter=True)
    p = edit.load(d)
    pos = (p.get("presenter") or {}).get("position", "bottom-right")
    incoming = {**p, "presenter": {"asset": asset["id"], "start": 0,
                "end": min(p["source"]["duration"], asset["duration"]),
                "position": pos, "voice": True, "transparent": False}}
    updated = edit.validate(incoming, p)
    updated["revision"] += 1
    edit.write_json(d/"project.json", updated)
