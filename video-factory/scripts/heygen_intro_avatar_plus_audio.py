#!/usr/bin/env python3
"""Generate a short HeyGen avatar intro plus full-length audio narration."""

import argparse
import json
import os
import time
import urllib.request
from pathlib import Path

import requests


API_BASE = "https://api.heygen.com/v3"


def load_env(path: Path) -> dict[str, str]:
    env = {}
    if not path.exists():
        return env
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        env[key.strip()] = value.strip().strip('"').strip("'")
    return env


def request_json(method: str, url: str, api_key: str, **kwargs) -> dict:
    headers = kwargs.pop("headers", {})
    headers["x-api-key"] = api_key
    response = requests.request(method, url, headers=headers, timeout=120, **kwargs)
    try:
        payload = response.json()
    except Exception:
        payload = {"raw": response.text[:500]}
    if response.status_code >= 400:
        raise RuntimeError(f"HeyGen API {response.status_code}: {json.dumps(payload, ensure_ascii=False)}")
    return payload


def download(url: str, output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(url, timeout=300) as response:
        output.write_bytes(response.read())


def find_url(payload: dict, keys: tuple[str, ...]) -> str | None:
    if isinstance(payload, dict):
        for key in keys:
            value = payload.get(key)
            if isinstance(value, str) and value.startswith("http"):
                return value
        for value in payload.values():
            found = find_url(value, keys) if isinstance(value, dict) else None
            if found:
                return found
    return None


def sanitize_urls(payload):
    if isinstance(payload, dict):
        return {
            key: "[removed]"
            if key in {"audio_url", "video_url", "url", "download_url"}
            else sanitize_urls(value)
            for key, value in payload.items()
        }
    if isinstance(payload, list):
        return [sanitize_urls(value) for value in payload]
    return payload


def generate_speech(api_key: str, voice_id: str, text: str, audio_out: Path, meta_out: Path) -> dict:
    payload = {
        "text": text,
        "voice_id": voice_id,
        "input_type": "text",
        "speed": 1,
    }
    data = request_json(
        "POST",
        f"{API_BASE}/voices/speech",
        api_key,
        headers={"Content-Type": "application/json"},
        json=payload,
    )
    audio_url = find_url(data, ("audio_url", "url"))
    if not audio_url:
        raise RuntimeError(f"HeyGen speech response did not include an audio URL: {json.dumps(data, ensure_ascii=False)[:800]}")
    download(audio_url, audio_out)
    sanitized = sanitize_urls(data)
    meta_out.write_text(json.dumps(sanitized, ensure_ascii=False, indent=2), encoding="utf-8")
    return data


def generate_video_audio(
    text: str,
    audio_out: Path,
    meta_out: Path,
    env: dict[str, str],
    heygen_api_key: str,
    heygen_voice_id: str,
    audio_provider: str = "",
) -> dict:
    """Generate narration with an explicitly selected provider."""
    selected = (audio_provider or env.get("VIDEO_AUDIO_PROVIDER", "voice-ai")).strip().lower().replace("_", "-")
    if selected in {"voice-ai", "voiceai"}:
        if not env.get("VOICE_API_KEY"):
            raise RuntimeError("VOICE_API_KEY is required for --audio-provider voice-ai.")
        from voice_ai_tts import synthesize

        voice_env = {**env}
        return synthesize(
            text,
            audio_out,
            meta_out,
            voice_env,
            provider=voice_env.get("VOICE_API_PROVIDER", ""),
            voice_id=voice_env.get("VOICE_API_VOICE_ID", ""),
            model_id=voice_env.get("VOICE_API_MODEL_ID", ""),
            language_code=voice_env.get("VOICE_API_LANGUAGE_CODE", ""),
        )
    if selected == "heygen":
        return generate_speech(heygen_api_key, heygen_voice_id, text, audio_out, meta_out)
    raise RuntimeError(f"Unknown audio provider: {selected}. Use heygen or voice-ai.")


def generate_avatar_video(
    api_key: str,
    avatar_id: str,
    voice_id: str,
    script: str,
    title: str,
    video_out: Path,
    meta_out: Path,
    resolution: str,
    aspect_ratio: str,
    engine_type: str,
) -> dict:
    payload = {
        "type": "avatar",
        "avatar_id": avatar_id,
        "script": script,
        "voice_id": voice_id,
        "title": title,
        "resolution": resolution,
        "aspect_ratio": aspect_ratio,
        "output_format": "mp4",
        "engine": {"type": engine_type},
    }
    created = request_json(
        "POST",
        f"{API_BASE}/videos",
        api_key,
        headers={"Content-Type": "application/json"},
        json=payload,
    )
    video_id = None
    data = created.get("data")
    if isinstance(data, dict):
        video_id = data.get("video_id") or data.get("id")
    video_id = video_id or created.get("video_id") or created.get("id")
    if not video_id:
        raise RuntimeError(f"HeyGen video response did not include video_id: {json.dumps(created, ensure_ascii=False)[:800]}")

    final = created
    for _ in range(90):
        time.sleep(8)
        final = request_json("GET", f"{API_BASE}/videos/{video_id}", api_key)
        status_blob = json.dumps(final, ensure_ascii=False).lower()
        if any(word in status_blob for word in ("completed", '"success"', '"done"')):
            break
        if any(word in status_blob for word in ("failed", "error")):
            raise RuntimeError(f"HeyGen video failed: {json.dumps(final, ensure_ascii=False)[:1000]}")
    else:
        raise RuntimeError(f"Timed out waiting for HeyGen video {video_id}")

    video_url = find_url(final, ("video_url", "url", "download_url"))
    if not video_url:
        raise RuntimeError(f"Completed HeyGen video did not include a video URL: {json.dumps(final, ensure_ascii=False)[:1000]}")
    download(video_url, video_out)
    meta_out.write_text(json.dumps(sanitize_urls(final), ensure_ascii=False, indent=2), encoding="utf-8")
    return final


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--slug", required=True)
    parser.add_argument("--transcript", required=True)
    parser.add_argument("--intro-script", required=True)
    parser.add_argument("--audio-out", required=True)
    parser.add_argument("--audio-meta-out", required=True)
    parser.add_argument("--avatar-out", required=True)
    parser.add_argument("--avatar-meta-out", required=True)
    parser.add_argument("--skip-avatar", action="store_true")
    parser.add_argument("--audio-provider", choices=("heygen", "voice-ai"), help="Provider for narration audio; defaults to VIDEO_AUDIO_PROVIDER or voice-ai")
    parser.add_argument("--env", default=".env")
    args = parser.parse_args()

    env = {**os.environ, **load_env(Path(args.env))}
    api_key = env.get("HEYGEN_API_KEY", "")
    voice_id = env.get("HEYGEN_VOICE_ID", "")
    avatar_id = env.get("HEYGEN_AVATAR_ID", "")
    audio_provider = (args.audio_provider or env.get("VIDEO_AUDIO_PROVIDER", "voice-ai")).strip().lower()
    if audio_provider == "voice-ai" and not env.get("VOICE_API_KEY"):
        raise SystemExit("Missing VOICE_API_KEY for --audio-provider voice-ai.")
    if audio_provider == "heygen" and (not api_key or not voice_id):
        raise SystemExit("Missing HEYGEN_API_KEY or HEYGEN_VOICE_ID.")
    if not args.skip_avatar and (not api_key or not voice_id):
        raise SystemExit("Missing HEYGEN_API_KEY or HEYGEN_VOICE_ID for avatar generation.")
    if not args.skip_avatar and not avatar_id:
        raise SystemExit("Missing HEYGEN_AVATAR_ID.")

    transcript = Path(args.transcript).read_text(encoding="utf-8-sig").strip()
    intro_script = Path(args.intro_script).read_text(encoding="utf-8-sig").strip()
    generate_video_audio(
        transcript,
        Path(args.audio_out),
        Path(args.audio_meta_out),
        env,
        api_key,
        voice_id,
        audio_provider=audio_provider,
    )
    if not args.skip_avatar:
        generate_avatar_video(
            api_key,
            avatar_id,
            voice_id,
            intro_script,
            f"{args.slug} intro",
            Path(args.avatar_out),
            Path(args.avatar_meta_out),
            env.get("HEYGEN_RESOLUTION", "720p") or "720p",
            env.get("HEYGEN_ASPECT_RATIO", "16:9") or "16:9",
            env.get("HEYGEN_ENGINE_TYPE", "avatar_iv") or "avatar_iv",
        )


if __name__ == "__main__":
    main()
