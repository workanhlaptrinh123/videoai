#!/usr/bin/env python3
"""
Video Factory Web Gallery & Player
Serves rendered videos, previews, and metadata on video.emtroly.online
"""

import os
import json
import mimetypes
import urllib.parse
from http import HTTPStatus
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from datetime import datetime

PORT = int(os.environ.get("PORT", 8091))
BASE_DIR = Path(__file__).resolve().parent
FONTS = {f"/fonts/{name}": BASE_DIR.parent / "assets" / "fonts" / name
         for name in ("be-vietnam-pro.css", "BeVietnamPro-SemiBold.ttf")}

def get_video_list():
    videos = []
    search_dirs = [
        BASE_DIR / "output",
        BASE_DIR / "renders",
        BASE_DIR / "workspaces"
    ]

    seen = set()
    for sdir in search_dirs:
        if not sdir.exists():
            continue
        for root, _, files in os.walk(sdir):
            for f in files:
                if f.lower().endswith(".mp4"):
                    p = Path(root) / f
                    if str(p) in seen:
                        continue
                    seen.add(str(p))
                    rel_path = p.relative_to(BASE_DIR)
                    stat = p.stat()

                    # Try finding a thumbnail
                    thumb_url = None
                    parent = p.parent
                    for possible_thumb in ["preview/frame_3s.jpg", "frames/frame-1s.jpg", "verification/frame_3s.jpg"]:
                        tpath = parent / possible_thumb
                        if tpath.exists():
                            thumb_url = f"/stream/{tpath.relative_to(BASE_DIR)}"
                            break

                    videos.append({
                        "name": f,
                        "folder": p.parent.name,
                        "rel_path": str(rel_path),
                        "stream_url": f"/stream/{rel_path}",
                        "download_url": f"/stream/{rel_path}?download=1",
                        "thumb_url": thumb_url,
                        "size_mb": round(stat.st_size / (1024 * 1024), 2),
                        "mtime": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
                        "timestamp": stat.st_mtime
                    })

    videos.sort(key=lambda x: x["timestamp"], reverse=True)
    return videos

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Nhà Máy Sản Xuất Video · Studio Gallery</title>
  <link rel="stylesheet" href="/fonts/be-vietnam-pro.css">
  <style>
    :root {
      --bg: #090d16;
      --card-bg: #111827;
      --card-border: #1f293d;
      --primary: #38bdf8;
      --accent: #818cf8;
      --text: #f3f4f6;
      --text-muted: #9ca3af;
      --radius: 16px;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: "Be Vietnam Pro", Arial, sans-serif;
      font-weight: 600;
      font-synthesis: none;
      background: var(--bg);
      color: var(--text);
      min-height: 100vh;
      padding-bottom: 60px;
    }
    header {
      background: rgba(17, 24, 39, 0.85);
      backdrop-filter: blur(12px);
      border-bottom: 1px solid var(--card-border);
      padding: 20px 32px;
      position: sticky;
      top: 0;
      z-index: 50;
      display: flex;
      justify-content: space-between;
      align-items: center;
    }
    .brand {
      display: flex;
      align-items: center;
      gap: 12px;
      text-decoration: none;
      color: #fff;
    }
    .brand-icon {
      width: 40px;
      height: 40px;
      background: linear-gradient(135deg, var(--primary), var(--accent));
      border-radius: 12px;
      display: grid;
      place-items: center;
      font-size: 20px;
    }
    .brand-title h1 { font-size: 18px; font-weight: 600; }
    .brand-title p { font-size: 12px; color: var(--text-muted); }
    .stats-badge {
      background: rgba(56, 189, 248, 0.1);
      border: 1px solid rgba(56, 189, 248, 0.25);
      color: var(--primary);
      padding: 6px 14px;
      border-radius: 20px;
      font-size: 13px;
      font-weight: 600;
    }
    .container {
      max-width: 1380px;
      margin: 32px auto;
      padding: 0 24px;
    }
    .hero {
      background: linear-gradient(180deg, rgba(30, 41, 59, 0.5) 0%, rgba(15, 23, 42, 0) 100%);
      border: 1px solid var(--card-border);
      border-radius: var(--radius);
      padding: 28px;
      margin-bottom: 32px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 20px;
    }
    .search-box {
      flex: 1;
      min-width: 280px;
      max-width: 400px;
      position: relative;
    }
    .search-box input {
      width: 100%;
      background: #0f172a;
      border: 1px solid var(--card-border);
      color: #fff;
      padding: 12px 18px;
      border-radius: 12px;
      font-size: 14px;
      outline: none;
      transition: all 0.2s;
    }
    .search-box input:focus {
      border-color: var(--primary);
      box-shadow: 0 0 0 3px rgba(56, 189, 248, 0.15);
    }
    .grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
      gap: 24px;
    }
    .video-card {
      background: var(--card-bg);
      border: 1px solid var(--card-border);
      border-radius: var(--radius);
      overflow: hidden;
      display: flex;
      flex-direction: column;
      transition: transform 0.2s, border-color 0.2s, box-shadow 0.2s;
    }
    .video-card:hover {
      transform: translateY(-4px);
      border-color: rgba(56, 189, 248, 0.4);
      box-shadow: 0 12px 30px rgba(0, 0, 0, 0.4);
    }
    .video-preview {
      width: 100%;
      aspect-ratio: 16 / 9;
      background: #000;
      position: relative;
      overflow: hidden;
    }
    .video-preview video {
      width: 100%;
      height: 100%;
      object-fit: cover;
    }
    .video-info {
      padding: 18px;
      display: flex;
      flex-direction: column;
      gap: 10px;
      flex: 1;
    }
    .video-name {
      font-size: 15px;
      font-weight: 600;
      color: #fff;
      line-height: 1.4;
      word-break: break-word;
    }
    .video-meta {
      display: flex;
      justify-content: space-between;
      font-size: 12px;
      color: var(--text-muted);
    }
    .badge {
      background: rgba(255, 255, 255, 0.06);
      padding: 3px 8px;
      border-radius: 6px;
      font-size: 11px;
    }
    .video-actions {
      display: flex;
      gap: 8px;
      margin-top: auto;
      padding-top: 10px;
    }
    .btn {
      flex: 1;
      text-align: center;
      text-decoration: none;
      padding: 9px 14px;
      border-radius: 10px;
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
      transition: all 0.2s;
    }
    .btn-play {
      background: rgba(56, 189, 248, 0.15);
      color: var(--primary);
      border: 1px solid rgba(56, 189, 248, 0.3);
    }
    .btn-play:hover {
      background: var(--primary);
      color: #090d16;
    }
    .btn-download {
      background: rgba(255, 255, 255, 0.05);
      color: var(--text-muted);
      border: 1px solid var(--card-border);
    }
    .btn-download:hover {
      background: rgba(255, 255, 255, 0.1);
      color: #fff;
    }
    /* Modal */
    .modal {
      position: fixed;
      inset: 0;
      background: rgba(0, 0, 0, 0.85);
      backdrop-filter: blur(10px);
      display: none;
      place-items: center;
      z-index: 100;
      padding: 24px;
    }
    .modal.active { display: grid; }
    .modal-content {
      background: var(--card-bg);
      border: 1px solid var(--card-border);
      border-radius: var(--radius);
      width: 100%;
      max-width: 900px;
      overflow: hidden;
      box-shadow: 0 25px 50px -12px rgba(0, 0, 0, 0.7);
    }
    .modal-header {
      padding: 16px 20px;
      border-bottom: 1px solid var(--card-border);
      display: flex;
      justify-content: space-between;
      align-items: center;
    }
    .modal-close {
      background: none;
      border: none;
      color: var(--text-muted);
      font-size: 24px;
      cursor: pointer;
    }
    .modal-body video {
      width: 100%;
      max-height: 70vh;
      background: #000;
    }
  </style>
</head>
<body>

<header>
  <a href="/" class="brand">
    <div class="brand-icon">🎬</div>
    <div class="brand-title">
      <h1>Nhà Máy Sản Xuất Video</h1>
      <p>HyperFrames & AI Video Studio</p>
    </div>
  </a>
  <div class="stats-badge" id="video-count">Đang tải...</div>
</header>

<div class="container">
  <div class="hero">
    <div>
      <h2 style="font-size: 20px; font-weight: 600; margin-bottom: 6px;">Kho Video Đã Xuất Bản</h2>
      <p style="font-size: 14px; color: var(--text-muted);">Tự động đồng bộ các video tạo bởi Telegram Bot, HyperFrames và Pexels.</p>
    </div>
    <div class="search-box">
      <input type="text" id="search" placeholder="🔍 Tìm kiếm video..." oninput="filterVideos()">
    </div>
  </div>

  <div class="grid" id="video-grid"></div>
</div>

<div class="modal" id="player-modal" onclick="closeModal(event)">
  <div class="modal-content" onclick="event.stopPropagation()">
    <div class="modal-header">
      <h3 id="modal-title" style="font-size: 16px; font-weight: 600;">Xem Video</h3>
      <button class="modal-close" onclick="closeModal()">&times;</button>
    </div>
    <div class="modal-body">
      <video id="modal-video" controls autoplay></video>
    </div>
  </div>
</div>

<script>
let allVideos = [];

async function loadVideos() {
  try {
    const res = await fetch('/api/videos');
    allVideos = await res.json();
    document.getElementById('video-count').innerText = `${allVideos.length} Videos Rendered`;
    renderVideos(allVideos);
  } catch (err) {
    console.error('Error loading videos:', err);
  }
}

function renderVideos(videos) {
  const grid = document.getElementById('video-grid');
  if (!videos.length) {
    grid.innerHTML = '<p style="grid-column: 1/-1; text-align: center; color: var(--text-muted); padding: 40px;">Không tìm thấy video nào.</p>';
    return;
  }
  grid.innerHTML = videos.map(v => `
    <div class="video-card">
      <div class="video-preview">
        <video preload="metadata" src="${v.stream_url}#t=0.5" muted onmouseover="this.play()" onmouseout="this.pause()"></video>
      </div>
      <div class="video-info">
        <div class="video-name">${v.name}</div>
        <div class="video-meta">
          <span class="badge">${v.folder}</span>
          <span>${v.size_mb} MB · ${v.mtime.split(' ')[0]}</span>
        </div>
        <div class="video-actions">
          <button class="btn btn-play" onclick="playVideo('${v.stream_url}', '${v.name.replace(/'/g, "\\'")}')">▶ Xem Full</button>
          <a class="btn btn-download" href="${v.download_url}" download="${v.name}">⬇ Tải về</a>
        </div>
      </div>
    </div>
  `).join('');
}

function filterVideos() {
  const q = document.getElementById('search').value.toLowerCase();
  const filtered = allVideos.filter(v => v.name.toLowerCase().includes(q) || v.folder.toLowerCase().includes(q));
  renderVideos(filtered);
}

function playVideo(url, name) {
  document.getElementById('modal-title').innerText = name;
  const vid = document.getElementById('modal-video');
  vid.src = url;
  document.getElementById('player-modal').classList.add('active');
}

function closeModal() {
  const vid = document.getElementById('modal-video');
  vid.pause();
  vid.src = '';
  document.getElementById('player-modal').classList.remove('active');
}

document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') closeModal();
});

loadVideos();
</script>

</body>
</html>
"""

class VideoServerHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path in FONTS:
            self.serve_file(FONTS[path], parsed.query)
            return

        if path == "/health" or path == "/health/":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"status":"ok","service":"video-factory"}')
            return

        if path == "/api/videos":
            videos = get_video_list()
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(json.dumps(videos, ensure_ascii=False).encode("utf-8"))
            return

        if path.startswith("/stream/"):
            rel = urllib.parse.unquote(path[len("/stream/"):])
            filepath = BASE_DIR / rel
            if not filepath.exists() or not filepath.is_file():
                self.send_error(404, "File Not Found")
                return
            self.serve_file(filepath, parsed.query)
            return

        # Default: serve dashboard
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(HTML_TEMPLATE.encode("utf-8"))

    def serve_file(self, filepath, query):
        params = urllib.parse.parse_qs(query)
        is_download = "download" in params

        stat = filepath.stat()
        file_size = stat.st_size
        mime_type, _ = mimetypes.guess_type(str(filepath))
        mime_type = mime_type or "application/octet-stream"

        range_header = self.headers.get("Range")
        if range_header and not is_download:
            try:
                bytes_range = range_header.strip().split("=")[1]
                start_str, end_str = bytes_range.split("-")
                start = int(start_str) if start_str else 0
                end = int(end_str) if end_str else file_size - 1
                end = min(end, file_size - 1)
                length = end - start + 1

                self.send_response(HTTPStatus.PARTIAL_CONTENT)
                self.send_header("Content-Type", mime_type)
                self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
                self.send_header("Content-Length", str(length))
                self.send_header("Accept-Ranges", "bytes")
                self.end_headers()

                with open(filepath, "rb") as f:
                    f.seek(start)
                    self.wfile.write(f.read(length))
                return
            except Exception:
                pass

        self.send_response(200)
        self.send_header("Content-Type", mime_type)
        self.send_header("Content-Length", str(file_size))
        self.send_header("Accept-Ranges", "bytes")
        if is_download:
            self.send_header("Content-Disposition", f'attachment; filename="{filepath.name}"')
        self.end_headers()

        with open(filepath, "rb") as f:
            while chunk := f.read(64 * 1024):
                self.wfile.write(chunk)

if __name__ == "__main__":
    print(f"Starting Video Factory Web on port {PORT}...")
    server = ThreadingHTTPServer(("0.0.0.0", PORT), VideoServerHandler)
    server.serve_forever()
