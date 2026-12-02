#!/usr/bin/env python3
"""
Pexels Stock Video Fetcher & Downloader
Usage:
    python3 scripts/fetch_pexels_video.py --query "technology" --orientation portrait --trim 10 --output input/pexels_demo.mp4
"""

import os
import sys
import json
import argparse
import urllib.request
import urllib.parse
import subprocess
from pathlib import Path


def load_env_api_key(env_path):
    """Load PEXELS_API_KEY from .env file or environment variables."""
    key = os.environ.get("PEXELS_API_KEY")
    if key:
        return key

    env_file = Path(env_path)
    if env_file.exists():
        with open(env_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith("PEXELS_API_KEY="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
    return None


def search_pexels_videos(api_key, query, orientation="portrait", per_page=5, page=1, *, timeout=30):
    """Query Pexels Video Search API."""
    url = f"https://api.pexels.com/videos/search?query={urllib.parse.quote(query)}&orientation={orientation}&per_page={per_page}&page={page}"
    req = urllib.request.Request(url)
    req.add_header("Authorization", api_key)
    req.add_header("User-Agent", "AntigravityVideoFactory/1.0")

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status == 200:
                return json.loads(resp.read().decode("utf-8"))
            else:
                print(f"[ERROR] Pexels API returned HTTP {resp.status}")
                return None
    except Exception as e:
        print(f"[ERROR] Failed to query Pexels API: {e}")
        return None


def pick_best_file(video_files, target_quality="hd", target_orientation="portrait"):
    """Select the best matching video_file based on quality and aspect ratio."""
    if not video_files:
        return None

    # Filter MP4 files
    mp4_files = [f for f in video_files if f.get("file_type") == "video/mp4"]
    if not mp4_files:
        mp4_files = video_files

    # Try matching resolution preference
    if target_quality in ["hd", "1080p"]:
        # Prefer 1080p (1080x1920 or 1920x1080) or 720p HD
        hd_matches = [f for f in mp4_files if f.get("quality") == "hd"]
        if hd_matches:
            # Sort by width/height to get highest resolution HD
            hd_matches.sort(key=lambda x: (x.get("width", 0) * x.get("height", 0)), reverse=True)
            return hd_matches[0]
    elif target_quality in ["sd", "720p"]:
        sd_matches = [f for f in mp4_files if f.get("quality") == "sd"]
        if sd_matches:
            sd_matches.sort(key=lambda x: (x.get("width", 0) * x.get("height", 0)), reverse=True)
            return sd_matches[0]

    # Fallback to file with maximum resolution
    mp4_files.sort(key=lambda x: (x.get("width", 0) * x.get("height", 0)), reverse=True)
    return mp4_files[0]


def download_file(url, dest_path):
    """Download a file with progress info."""
    dest_path = Path(dest_path)
    dest_path.parent.mkdir(parents=True, exist_ok=True)

    print(f"[INFO] Downloading video from {url[:60]}... -> {dest_path}")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req) as resp, open(dest_path, "wb") as out_f:
        total_size = int(resp.headers.get("content-length", 0))
        downloaded = 0
        chunk_size = 64 * 1024
        while True:
            chunk = resp.read(chunk_size)
            if not chunk:
                break
            out_f.write(chunk)
            downloaded += len(chunk)
            if total_size > 0:
                pct = int(downloaded / total_size * 100)
                sys.stdout.write(f"\r[DOWNLOADING] {downloaded}/{total_size} bytes ({pct}%)")
                sys.stdout.flush()
    print("\n[SUCCESS] Download completed!")
    return True


def trim_video_ffmpeg(src_path, dest_path, duration_sec):
    """Trim video to exact duration in seconds using ffmpeg."""
    src_path = Path(src_path)
    dest_path = Path(dest_path)
    dest_path.parent.mkdir(parents=True, exist_ok=True)

    temp_trimmed = dest_path.with_name(f"temp_trimmed_{dest_path.name}")

    cmd = [
        "ffmpeg", "-y",
        "-ss", "0",
        "-i", str(src_path),
        "-t", str(duration_sec),
        "-c:v", "libx264",
        "-c:a", "aac",
        "-pix_fmt", "yuv420p",
        str(temp_trimmed)
    ]
    print(f"[INFO] Trimming video to {duration_sec}s using ffmpeg...")
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if res.returncode == 0:
        if temp_trimmed != dest_path:
            temp_trimmed.replace(dest_path)
        print(f"[SUCCESS] Trimmed video saved to {dest_path}")
        return True
    else:
        print(f"[ERROR] ffmpeg trimming failed: {res.stderr}")
        return False


def main():
    parser = argparse.ArgumentParser(description="Fetch and download Pexels stock video")
    parser.add_argument("--query", "-q", default="technology", help="Search keywords")
    parser.add_argument("--orientation", "-o", choices=["portrait", "landscape", "square"], default="portrait", help="Video orientation")
    parser.add_argument("--quality", "-k", choices=["hd", "sd", "1080p", "720p"], default="hd", help="Video quality")
    parser.add_argument("--min-duration", type=int, default=5, help="Minimum video duration (seconds)")
    parser.add_argument("--max-duration", type=int, default=60, help="Maximum video duration (seconds)")
    parser.add_argument("--output", "-out", help="Destination output filepath")
    parser.add_argument("--trim", "-t", type=float, help="Trim downloaded video to specified seconds")
    parser.add_argument("--env-path", default="/root/Apps/04_Nha_May_San_Xuat_Video/.env", help="Path to .env file")

    args = parser.parse_args()

    api_key = load_env_api_key(args.env_path)
    if not api_key:
        print("[ERROR] PEXELS_API_KEY not found in .env or environment!")
        sys.exit(1)

    print(f"[INFO] Searching Pexels videos for query='{args.query}', orientation='{args.orientation}'...")
    data = search_pexels_videos(api_key, args.query, orientation=args.orientation, per_page=15)

    if not data or not data.get("videos"):
        print("[ERROR] No videos found matching criteria.")
        sys.exit(1)

    videos = data["videos"]
    # Filter by duration if specified
    filtered = [v for v in videos if args.min_duration <= v.get("duration", 0) <= args.max_duration]
    selected_video = filtered[0] if filtered else videos[0]

    print(f"[INFO] Found {len(videos)} videos. Selected Video ID: {selected_video['id']} (Duration: {selected_video['duration']}s)")
    print(f"[INFO] Title/URL: {selected_video.get('url')}")

    best_file = pick_best_file(selected_video.get("video_files", []), target_quality=args.quality, target_orientation=args.orientation)
    if not best_file:
        print("[ERROR] No suitable MP4 video file found in Pexels response.")
        sys.exit(1)

    download_url = best_file.get("link")
    print(f"[INFO] Selected stream: quality={best_file.get('quality')}, res={best_file.get('width')}x{best_file.get('height')}")

    # Determine default output path
    if args.output:
        out_file = Path(args.output)
    else:
        safe_query = args.query.replace(" ", "_").lower()
        out_file = Path(f"input/pexels_{safe_query}_{selected_video['id']}.mp4")

    # Download video
    if args.trim:
        raw_download_path = out_file.with_name(f"raw_{out_file.name}")
        if download_file(download_url, raw_download_path):
            trim_video_ffmpeg(raw_download_path, out_file, args.trim)
            if raw_download_path.exists():
                raw_download_path.unlink()
    else:
        download_file(download_url, out_file)

    print(f"\n[DONE] Pexels video ready at: {out_file.resolve()}")


if __name__ == "__main__":
    main()
