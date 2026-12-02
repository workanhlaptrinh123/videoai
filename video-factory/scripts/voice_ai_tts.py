#!/usr/bin/env python3
"""Generate a video voiceover through the Voice AI public API.

The API is asynchronous: submit text, poll the request, then download the
returned audio URL. Credentials are read from the project .env or the process
environment and are never written to metadata.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path
from typing import Any


DEFAULT_API_URL = "https://api.giongai.cloud/v1"
DEFAULT_VOICE_ID = "pNInz6obpgDQGcFmaJgB"
DEFAULT_PROVIDER = "elevenlabs"
DEFAULT_MODEL_ID = "eleven_v3"
DEFAULT_LANGUAGE_CODE = "Vietnamese"
LEGACY_API_URL = "https://api.taogiongai.com/v1"


class VoiceAPIError(RuntimeError):
    """An actionable error returned by the Voice AI API or its transport."""


def load_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def env_value(env: dict[str, str], name: str, default: str = "") -> str:
    return os.environ.get(name, env.get(name, default)).strip()


def voice_options(env: dict[str, str], *, giongai: bool) -> dict[str, str]:
    defaults = {
        "provider": DEFAULT_PROVIDER if giongai else "minimax",
        "voice_id": DEFAULT_VOICE_ID if giongai else "b2d15d82-ec3b-4e8d-bca7-0afa39c69c56",
        "model_id": DEFAULT_MODEL_ID if giongai else "speech-2.8-turbo",
        "language_code": DEFAULT_LANGUAGE_CODE,
    }
    values = {}
    for name, default in defaults.items():
        value = env_value(env, ("GIONGAI_" if giongai else "VOICE_API_") + name.upper())
        if giongai and not value:
            value = env_value(env, "VOICE_API_" + name.upper())
        values[name] = value or default
    return values


def is_direct_giongai(api_url: str) -> bool:
    parsed = urllib.parse.urlsplit(api_url)
    return parsed.netloc.lower() in {"api.giongai.cloud", "api.taogiongai.com"} or parsed.path.rstrip("/") == "/v1"


def submit_url(api_url: str, voice_id: str, direct: bool) -> str:
    if not direct:
        return api_url
    return f"{api_url.rstrip('/')}/text-to-speech/{urllib.parse.quote(voice_id, safe='')}"


def request_url(api_url: str, direct: bool = False) -> str:
    if direct:
        return f"{api_url.rstrip('/')}/history"
    parsed = urllib.parse.urlsplit(api_url)
    path = parsed.path.rstrip("/")
    if path.endswith("/text-to-speech"):
        path = path[: -len("/text-to-speech")]
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, path + "/requests", "", ""))


def csrf_bootstrap(opener: urllib.request.OpenerDirector, cookie_jar: CookieJar, api_url: str) -> str:
    """Fetch a CSRF cookie for older deployments that protect POST with CSRF."""
    parsed = urllib.parse.urlsplit(api_url)
    register_url = urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, "/register/", "", ""))
    try:
        with opener.open(urllib.request.Request(register_url, headers={"User-Agent": "NhaMayVideo/1.0"}), timeout=20):
            pass
    except (urllib.error.HTTPError, urllib.error.URLError):
        return ""
    for cookie in cookie_jar:
        if cookie.name == "csrftoken":
            return cookie.value
    return ""


def parse_payload(raw: bytes, content_type: str) -> Any:
    if "json" not in content_type.lower():
        return raw
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise VoiceAPIError("Voice AI trả về JSON không hợp lệ.") from exc


def error_message(payload: Any, status: int) -> str:
    if isinstance(payload, dict):
        for key in ("error", "detail", "message"):
            value = payload.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
            if isinstance(value, dict):
                nested = value.get("message") or value.get("detail")
                if nested:
                    return str(nested)
    return f"Voice AI trả về lỗi HTTP {status}."


def http_json(
    opener: urllib.request.OpenerDirector,
    method: str,
    url: str,
    api_key: str,
    body: dict[str, Any] | None = None,
    csrf_token: str = "",
    referer: str = "",
    direct: bool = False,
) -> Any:
    headers = {
        "Accept": "application/json",
        "User-Agent": "NhaMayVideo/1.0",
    }
    if direct:
        headers["xi-api-key"] = api_key
    else:
        headers["Authorization"] = f"Bearer {api_key}"
    if referer:
        headers["Referer"] = referer
    if csrf_token:
        headers["X-CSRFToken"] = csrf_token
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with opener.open(request, timeout=120) as response:
            return parse_payload(response.read(), response.headers.get("Content-Type", ""))
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            payload = parse_payload(raw, exc.headers.get("Content-Type", ""))
        except VoiceAPIError:
            payload = raw
        raise VoiceAPIError(error_message(payload, exc.code)) from exc
    except urllib.error.URLError as exc:
        raise VoiceAPIError(f"Không thể kết nối Voice AI: {exc.reason}") from exc


def find_value(payload: Any, keys: set[str]) -> Any:
    if isinstance(payload, dict):
        for key, value in payload.items():
            if key.lower() in keys and value:
                return value
        for value in payload.values():
            found = find_value(value, keys)
            if found is not None:
                return found
    elif isinstance(payload, list):
        for value in payload:
            found = find_value(value, keys)
            if found is not None:
                return found
    return None


def find_audio_url(payload: Any) -> str | None:
    value = find_value(payload, {"audio_url", "audiourl", "download_url", "downloadurl"})
    if isinstance(value, str) and value.startswith(("http://", "https://")):
        return value
    return None


def find_request_id(payload: Any) -> str | None:
    value = find_value(payload, {"request_id", "requestid", "task_id", "taskid", "id"})
    return str(value) if value else None


def status_of(payload: Any) -> str:
    value = find_value(payload, {"status"})
    return str(value or "").lower()


def sanitize_metadata(payload: Any) -> Any:
    """Keep metadata useful without copying temporary audio URLs."""
    if isinstance(payload, dict):
        return {
            key: "[removed]"
            if re.search(
                r"(?:^|_)(?:(?:audio|download|preview)?_?url|api_?key|token|secret|password|email|user_id)$",
                key,
                re.I,
            )
            else sanitize_metadata(value)
            for key, value in payload.items()
        }
    if isinstance(payload, list):
        return [sanitize_metadata(value) for value in payload]
    return payload


def download(url: str, output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": "NhaMayVideo/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            output.write_bytes(response.read())
    except (urllib.error.HTTPError, urllib.error.URLError) as exc:
        raise VoiceAPIError(f"Không thể tải audio từ Voice AI: {exc}") from exc


def synthesize(
    text: str,
    output: Path,
    metadata_output: Path | None,
    env: dict[str, str],
    provider: str = "",
    voice_id: str = "",
    model_id: str = "",
    language_code: str = "",
    timeout: float = 300,
    poll_interval: float = 3,
    idempotency_key: str = "",
) -> dict[str, Any]:
    api_key = env_value(env, "GIONGAI_API_KEY")
    giongai = bool(api_key)
    if giongai:
        api_url = env_value(env, "GIONGAI_BASE_URL") or DEFAULT_API_URL
    else:
        api_url = env_value(env, "VOICE_API_BASE_URL") or LEGACY_API_URL
        api_key = env_value(env, "VOICE_API_KEY")
    if not api_key:
        raise VoiceAPIError("Thiếu GIONGAI_API_KEY trong .env hoặc biến môi trường.")
    options = voice_options(env, giongai=giongai)
    provider = provider or options["provider"]
    voice_id = voice_id or options["voice_id"]
    model_id = model_id or options["model_id"]
    language_code = language_code or options["language_code"]
    if not text.strip():
        raise VoiceAPIError("Nội dung đọc không được để trống.")

    direct = is_direct_giongai(api_url)
    cookie_jar = CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cookie_jar))
    csrf_token = "" if direct else csrf_bootstrap(opener, cookie_jar, api_url)
    headers_key = idempotency_key.strip()
    payload = {
        "text": text.strip(),
        "provider": provider,
        "voice_id": voice_id,
        "model_id": model_id,
        "language_code": language_code,
        "voice_settings": {
            "speed": float(env_value(env, "VOICE_API_SPEED", "1")),
            "pitch": 0,
            "vol": 1.0,
        },
        "export_transcript": False,
    }
    if headers_key:
        # The public API deduplicates retries only when this header is supplied.
        # It is intentionally opt-in so a failed request can be retried cleanly.
        request_headers = {"Idempotency-Key": headers_key}
    else:
        request_headers = {}

    # Add the optional idempotency header without duplicating the HTTP helper.
    if request_headers:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            submit_url(api_url, voice_id, direct),
            data=data,
            headers={
                "Accept": "application/json",
                ("xi-api-key" if direct else "Authorization"): api_key if direct else f"Bearer {api_key}",
                "Content-Type": "application/json",
                "Idempotency-Key": headers_key,
                "Referer": api_url,
                "User-Agent": "NhaMayVideo/1.0",
                **({"X-CSRFToken": csrf_token} if csrf_token else {}),
            },
            method="POST",
        )
        try:
            with opener.open(request, timeout=120) as response:
                submitted = parse_payload(response.read(), response.headers.get("Content-Type", ""))
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            try:
                submitted_payload = parse_payload(raw, exc.headers.get("Content-Type", ""))
            except VoiceAPIError:
                submitted_payload = raw
            raise VoiceAPIError(error_message(submitted_payload, exc.code)) from exc
        except urllib.error.URLError as exc:
            raise VoiceAPIError(f"Không thể kết nối Voice AI: {exc.reason}") from exc
    else:
        submitted = http_json(
            opener,
            "POST",
            submit_url(api_url, voice_id, direct),
            api_key,
            payload,
            csrf_token,
            api_url,
            direct,
        )

    if isinstance(submitted, (bytes, bytearray)):
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(submitted)
        result = {"status": "completed", "audio_file": str(output)}
        if metadata_output:
            metadata_output.parent.mkdir(parents=True, exist_ok=True)
            metadata_output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        return result

    audio_url = find_audio_url(submitted)
    request_id = find_request_id(submitted)
    if audio_url:
        download(audio_url, output)
        result = {"status": "completed", "request_id": request_id, "response": sanitize_metadata(submitted)}
    elif not request_id:
        raise VoiceAPIError("Voice AI không trả về request_id hoặc audio_url.")
    else:
        detail_url = f"{request_url(api_url, direct).rstrip('/')}/{urllib.parse.quote(request_id, safe='')}"
        deadline = time.monotonic() + timeout
        detail: Any = submitted
        while time.monotonic() < deadline:
            time.sleep(max(0.2, poll_interval))
            detail = http_json(opener, "GET", detail_url, api_key, referer=api_url, direct=direct)
            audio_url = find_audio_url(detail)
            state = status_of(detail)
            if audio_url or state in {"completed", "complete", "success", "succeeded", "done"}:
                if not audio_url:
                    raise VoiceAPIError("Voice AI báo hoàn tất nhưng không trả về audio_url.")
                download(audio_url, output)
                break
            if state in {"failed", "error", "cancelled", "canceled"}:
                detail_error = find_value(detail, {"error", "detail_error", "message"})
                raise VoiceAPIError(str(detail_error or "Voice AI tạo audio thất bại."))
        else:
            raise VoiceAPIError(f"Voice AI chưa hoàn tất sau {int(timeout)} giây (request {request_id}).")
        result = {"status": "completed", "request_id": request_id, "response": sanitize_metadata(detail)}

    if metadata_output:
        metadata_output.parent.mkdir(parents=True, exist_ok=True)
        metadata_output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Tạo voiceover cho video qua Voice AI")
    parser.add_argument("text", nargs="?", help="Nội dung đọc; nếu bỏ trống thì dùng --input")
    parser.add_argument("--input", help="File .txt chứa nội dung đọc")
    parser.add_argument("--output", required=True, help="File audio đầu ra, thường là .mp3")
    parser.add_argument("--metadata-output", help="File JSON metadata tùy chọn")
    parser.add_argument("--env", default=".env", help="File env của project")
    parser.add_argument("--provider", default="")
    parser.add_argument("--voice-id", default="")
    parser.add_argument("--model-id", default="")
    parser.add_argument("--language-code", default="")
    parser.add_argument("--timeout", type=float, default=300)
    parser.add_argument("--poll-interval", type=float, default=3)
    parser.add_argument("--idempotency-key", default="")
    args = parser.parse_args()

    if args.text and args.input:
        parser.error("Chỉ dùng một trong text hoặc --input.")
    if args.input:
        text = Path(args.input).read_text(encoding="utf-8-sig")
    elif args.text:
        text = args.text
    else:
        parser.error("Cần truyền text hoặc --input.")

    try:
        result = synthesize(
            text,
            Path(args.output),
            Path(args.metadata_output) if args.metadata_output else None,
            load_env(Path(args.env)),
            provider=args.provider,
            voice_id=args.voice_id,
            model_id=args.model_id,
            language_code=args.language_code,
            timeout=args.timeout,
            poll_interval=args.poll_interval,
            idempotency_key=args.idempotency_key,
        )
    except (OSError, VoiceAPIError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    print(json.dumps({"output": args.output, "status": result.get("status"), "request_id": result.get("request_id")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
