#!/usr/bin/env python3
"""Build HyperFrames composition for the video AI 'vuong dau go do' transcript."""

import json
import re
import subprocess
from pathlib import Path

from video_font import write_video_css


SLUG = "video_ai_vuong_dau_go_do"
INTRO_DURATION = 3.28
SPEED = 1.35


def ffprobe_duration(path: str) -> float:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", path],
        text=True,
    )
    return float(json.loads(out)["format"]["duration"])


def words_from(path: str) -> list[str]:
    return re.findall(r"\S+", Path(path).read_text(encoding="utf-8-sig"))


def ts_from(path: str) -> list[dict]:
    payload = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    data = payload.get("data", payload)
    return [w for w in data["word_timestamps"] if not str(w.get("word", "")).startswith("<")]


def make_groups(items: list[dict], max_words: int = 9) -> list[dict]:
    groups = []
    current = []
    for item in items:
        current.append(item)
        end_sentence = item["text"].rstrip().endswith((".", "?", "!", ":"))
        if len(current) >= max_words or (end_sentence and len(current) >= 4):
            groups.append({
                "start": current[0]["start"],
                "end": current[-1]["end"],
                "text": " ".join(w["text"] for w in current),
                "starts": [w["start"] for w in current],
            })
            current = []
    if current:
        groups.append({
            "start": current[0]["start"],
            "end": current[-1]["end"],
            "text": " ".join(w["text"] for w in current),
            "starts": [w["start"] for w in current],
        })
    return groups


def build_caption_data(composition_duration: float):
    intro_words = words_from(f"input/{SLUG}_intro.txt")
    intro_step = INTRO_DURATION / (len(intro_words) + 1)
    intro_items = [
        {"text": word, "start": round((i + 1) * intro_step, 3), "end": round((i + 1.65) * intro_step, 3)}
        for i, word in enumerate(intro_words)
    ]

    items = intro_items
    offset = INTRO_DURATION
    for part in (1, 2, 3):
        clean = words_from(f"input/{SLUG}_continuation_part{part}.txt")
        stamps = ts_from(f"input/{SLUG}_continuation_part{part}_timestamps.json")
        if len(clean) != len(stamps):
            raise RuntimeError(f"Part {part} word count mismatch: clean={len(clean)} timestamps={len(stamps)}")
        items.extend(
            {
                "text": word,
                "start": round(offset + float(stamp["start"]) / SPEED, 3),
                "end": round(offset + float(stamp["end"]) / SPEED, 3),
            }
            for word, stamp in zip(clean, stamps)
        )
        duration = float(json.loads(Path(f"input/{SLUG}_continuation_part{part}_timestamps.json").read_text(encoding="utf-8-sig")).get("data", {}).get("duration", stamps[-1]["end"]))
        offset += duration / SPEED

    groups = make_groups(items)
    captions, starts = [], []
    for i, group in enumerate(groups):
        next_start = groups[i + 1]["start"] if i + 1 < len(groups) else composition_duration
        end = min(composition_duration - 0.12, group["end"] + 0.18, next_start - 0.05)
        captions.append([round(group["start"], 3), round(end, 3), group["text"]])
        starts.append([round(v, 3) for v in group["starts"]])

    Path(f"input/{SLUG}_captions_clean_1_35x.json").write_text(
        json.dumps({"captions": captions, "captionWordStarts": starts}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return captions, starts


def write_files():
    cont_duration = ffprobe_duration(f"input/{SLUG}_continuation_heygen_1_35x.mp3")
    duration = round(INTRO_DURATION + cont_duration + 0.35, 2)
    captions, starts = build_caption_data(duration)
    captions_json = json.dumps(captions, ensure_ascii=False)
    starts_json = json.dumps(starts, ensure_ascii=False)

    Path("index.html").write_text(f"""<!DOCTYPE html>
<html lang="vi">
  <head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Học làm video A.I. theo kiểu vướng đâu gỡ đó</title>
    <link rel="stylesheet" href="styles.css">
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{duration}" data-width="1280" data-height="720">
      <div class="grid-bg"></div>
      <div class="brand"><img src="logo1.png" alt="Anh Lập Trình"></div>
      <video id="avatar" class="clip avatar-video" src="input/{SLUG}_avatar_heygen.mp4" muted playsinline data-start="0" data-duration="{INTRO_DURATION}" data-track-index="0"></video>
      <audio id="avatar-audio" class="clip" src="input/{SLUG}_avatar_audio.mp3" data-start="0" data-duration="{INTRO_DURATION}" data-track-index="1" data-volume="1"></audio>
      <audio id="voice" class="clip" src="input/{SLUG}_continuation_heygen_1_35x.mp3" data-start="{INTRO_DURATION}" data-duration="{round(cont_duration, 2)}" data-track-index="1" data-volume="1"></audio>
      <audio id="bgm" class="clip" src="assets/music/bgm-motivational.mp3" data-start="0" data-duration="{duration}" data-track-index="2" data-volume="0.07"></audio>

      <section id="scene-hook" class="scene clip avatar-scene" data-start="0" data-duration="{INTRO_DURATION}" data-track-index="10">
        <div class="hook-copy">
          <div class="eyebrow">HỌC VIDEO A.I.</div>
          <h1>Vướng Đâu<br><span>Gỡ Đó</span></h1>
          <p>Không copy công thức chung. Lấy sản phẩm thật của anh em làm trung tâm.</p>
        </div>
        <div class="avatar-frame"></div>
      </section>

      <section id="scene-realwork" class="scene clip" data-start="3.28" data-duration="11.5" data-track-index="10">
        <div class="eyebrow">KHÔNG CÓ MỘT CÔNG THỨC CHUNG</div>
        <h2>Mỗi ngành cần một nhịp dựng, kịch bản và asset khác nhau</h2>
        <div class="industry-grid">
          <div>Bất động sản</div><div>Mỹ phẩm</div><div>Kiến thức</div><div>Dịch vụ</div>
        </div>
      </section>

      <section id="scene-copy" class="scene clip split-scene" data-start="14.78" data-duration="12.0" data-track-index="10">
        <div>
          <div class="eyebrow">COPY TEMPLATE LÀ CHƯA ĐỦ</div>
          <h2>Video nhìn đẹp vẫn có thể không chạm đúng khách hàng</h2>
          <p>Prompt và template chỉ là điểm bắt đầu. Việc thật mới quyết định workflow cần chạy ra sao.</p>
        </div>
        <div class="quote-board">
          <span>Copy prompt</span>
          <span>Rập khuôn template</span>
          <strong>Khó chạm khách hàng</strong>
        </div>
      </section>

      <section id="scene-build" class="scene clip" data-start="26.78" data-duration="15.0" data-track-index="10">
        <div class="eyebrow">TRỌNG TÂM KHÓA HỌC</div>
        <h2>Tự dựng workflow video trong Antigravity</h2>
        <div class="steps">
          <div><b>01</b><span>Mang sản phẩm thật vào làm</span></div>
          <div><b>02</b><span>Tạo phiên bản đầu tiên</span></div>
          <div><b>03</b><span>Chạy thử và phát hiện lỗi</span></div>
          <div><b>04</b><span>Gỡ lỗi đến khi xuất bản</span></div>
        </div>
      </section>

      <section id="scene-support" class="scene clip split-scene" data-start="41.78" data-duration="12.5" data-track-index="10">
        <div>
          <div class="eyebrow">HỌC QUA VIỆC SỬA LỖI</div>
          <h2>Voice chưa mượt, caption lệch, asset chưa đúng thì gỡ ngay tại đó</h2>
          <p>Cần hỗ trợ thì trao đổi trong nhóm Zalo hoặc hẹn Zoom để xử lý kỹ thuật cùng nhau.</p>
        </div>
        <div class="workflow-card">
          <div>Voice</div><i></i><div>Caption</div><i></i><div>Asset</div><i></i><div>Render</div>
        </div>
      </section>

      <section id="scene-cta" class="scene clip cta-scene" data-start="54.28" data-duration="{round(duration - 54.28, 2)}" data-track-index="10">
        <div class="cta-kicker">LẤY VIỆC THẬT LÀM TRUNG TÂM</div>
        <h2>Làm chủ quy trình video tự động của riêng mình</h2>
        <p>Đó là con đường ngắn nhất để anh em thật sự làm chủ công cụ.</p>
      </section>

      <div id="caption-layer" class="caption-layer"></div>
      <div class="progress"><div id="progress-bar"></div></div>
    </div>
    <script src="https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"></script>
    <script>
      const DURATION = {duration};
      const captions = {captions_json};
      const captionWordStarts = {starts_json};
      const layer = document.getElementById("caption-layer");
      captions.forEach((cap, index) => {{
        const el = document.createElement("div");
        el.id = `cap-${{index}}`;
        el.className = "caption";
        const words = cap[2].split(/\\s+/);
        if (!captionWordStarts[index] || captionWordStarts[index].length !== words.length) {{
          throw new Error(`Caption ${{index}} word timestamps do not match its word count.`);
        }}
        el.innerHTML = words.map(word => `<span>${{word}}</span>`).join(" ");
        layer.appendChild(el);
      }});
      window.__timelines = window.__timelines || {{}};
      const tl = gsap.timeline({{ paused: true, defaults: {{ overwrite: "auto" }} }});
      tl.from(".brand", {{ opacity: 0, y: -20, duration: 0.45 }}, 0.15);
      tl.from("#scene-hook .eyebrow", {{ opacity: 0, x: -36, duration: 0.45 }}, 0.2);
      tl.from("#scene-hook h1", {{ opacity: 0, y: 40, duration: 0.55, ease: "expo.out" }}, 0.42);
      tl.from("#scene-hook p", {{ opacity: 0, y: 22, duration: 0.45 }}, 1.0);
      tl.from(".avatar-video", {{ opacity: 0, x: 80, scale: 0.94, duration: 0.55, ease: "power3.out" }}, 0.25);
      tl.from(".avatar-frame", {{ opacity: 0, scale: 0.92, duration: 0.6, ease: "power3.out" }}, 0.22);
      [["#scene-realwork",3.28],["#scene-copy",14.78],["#scene-build",26.78],["#scene-support",41.78],["#scene-cta",54.28]].forEach(([selector, start]) => {{
        tl.from(selector, {{ opacity: 0, y: 35, duration: 0.48, ease: "power3.out" }}, start);
      }});
      tl.from(".industry-grid div", {{ opacity: 0, y: 28, scale: 0.94, duration: 0.36, stagger: 0.22, ease: "back.out(1.4)" }}, 4.5);
      tl.from(".quote-board span, .quote-board strong", {{ opacity: 0, x: 55, duration: 0.36, stagger: 0.28, ease: "power3.out" }}, 16.0);
      tl.from(".steps div", {{ opacity: 0, y: 30, duration: 0.35, stagger: 0.42, ease: "back.out(1.5)" }}, 28.0);
      tl.from(".workflow-card > *", {{ opacity: 0, scale: 0.82, duration: 0.28, stagger: 0.18, ease: "back.out(1.5)" }}, 43.0);
      tl.from("#scene-cta > *", {{ opacity: 0, y: 32, duration: 0.44, stagger: 0.22, ease: "power3.out" }}, 54.6);
      tl.to("#progress-bar", {{ scaleX: 1, duration: DURATION, ease: "none" }}, 0);
      captions.forEach((cap, index) => {{
        const selector = `#cap-${{index}}`;
        const words = cap[2].split(/\\s+/);
        tl.fromTo(selector, {{ opacity: 0, y: 15 }}, {{ opacity: 1, y: 0, duration: 0.12 }}, cap[0]);
        words.forEach((word, wi) => {{
          tl.to(`${{selector}} span:nth-child(${{wi + 1}})`, {{ color: "#ffd84d", scale: 1.08, duration: 0.1 }}, captionWordStarts[index][wi]);
        }});
        tl.to(selector, {{ opacity: 0, y: -10, duration: 0.12 }}, cap[1] - 0.12);
        tl.set(selector, {{ opacity: 0 }}, cap[1]);
      }});
      window.__timelines.main = tl;
    </script>
  </body>
</html>
""", encoding="utf-8")

    template = Path("templates/avatar_intro_heygen_motion_graphics/styles.css.template")
    write_video_css(Path.cwd(), template.read_text(encoding="utf-8-sig"))


if __name__ == "__main__":
    write_files()
