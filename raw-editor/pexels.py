"""Fetch one optional stock cutaway for the MC's illustration window."""
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

import generate_voice as speech
from pipeline import HERE
from fetch_pexels_video import search_pexels_videos

MAX_DOWNLOAD = 32 * 1024 * 1024


def https_url(value, hosts):
    if not isinstance(value, str):
        return False
    url = urlsplit(value)
    return url.scheme == "https" and url.hostname in hosts and url.username is None


def download_cutaway(query, seconds, destination):
    if not query:
        return None
    key = speech.tts.env_value(speech.tts.load_env(HERE / ".env"), "PEXELS_API_KEY")
    if not key:
        return None
    try:
        result = search_pexels_videos(key, query, per_page=8, timeout=15)
        for video in (result or {}).get("videos", []):
            if not seconds <= video.get("duration", 0) <= 45:
                continue
            source = video.get("url")
            if not https_url(source, {"www.pexels.com", "pexels.com"}):
                continue
            files = [item for item in video.get("video_files", [])
                     if item.get("file_type") == "video/mp4"
                     and 540 <= (item.get("width") or 0) <= 1080
                     and (item.get("height") or 0) > item["width"]
                     and https_url(item.get("link"), {"videos.pexels.com", "www.pexels.com"})]
            if not files:
                continue
            chosen = min(files, key=lambda item: abs(item["width"] - 720))
            with urlopen(Request(chosen["link"], headers={"User-Agent": "VideoAI/1.0"}), timeout=15) as response:
                data = response.read(MAX_DOWNLOAD + 1)
            if not data or len(data) > MAX_DOWNLOAD:
                return None
            destination.write_bytes(data)
            return f"Pexels · {video['id']}", source
    except (OSError, TypeError, ValueError, AttributeError, KeyError):
        # A stock service failure should still produce a clip with local graphics.
        return None
    return None
