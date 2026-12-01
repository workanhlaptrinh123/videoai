#!/usr/bin/env python3
"""Build the HyperFrames composition for avatar-intro + HeyGen audio motion video."""

import html
import json
import re
from pathlib import Path


SLUG = "vuong_dau_go_do"
INTRO_DURATION = 4.08
CONTINUATION_SPEED = 1.1
CONTINUATION_AUDIO_DURATION = 56.17
COMPOSITION_DURATION = 60.6


def clean_words(path: str) -> list[str]:
    return re.findall(r"\S+", Path(path).read_text(encoding="utf-8-sig"))


def timestamp_words(path: str) -> list[dict]:
    payload = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    data = payload.get("data", payload)
    return [w for w in data["word_timestamps"] if not str(w.get("word", "")).startswith("<")]


def make_groups(words: list[dict], max_words: int = 9) -> list[dict]:
    groups = []
    current = []
    for word in words:
        current.append(word)
        sentence_end = word["text"].rstrip().endswith((".", "?", "!", ":"))
        if len(current) >= max_words or (sentence_end and len(current) >= 4):
            groups.append(
                {
                    "start": current[0]["start"],
                    "end": current[-1]["end"],
                    "text": " ".join(item["text"] for item in current),
                    "starts": [item["start"] for item in current],
                }
            )
            current = []
    if current:
        groups.append(
            {
                "start": current[0]["start"],
                "end": current[-1]["end"],
                "text": " ".join(item["text"] for item in current),
                "starts": [item["start"] for item in current],
            }
        )
    return groups


def build_captions() -> tuple[list[list], list[list[float]]]:
    intro_clean = clean_words("input/vuong_dau_go_do_intro.txt")
    full_ts = timestamp_words("input/vuong_dau_go_do_timestamps.json")
    intro_ts = full_ts[: len(intro_clean)]
    intro_items = [
        {"text": text, "start": round(float(ts["start"]), 3), "end": round(float(ts["end"]), 3)}
        for text, ts in zip(intro_clean, intro_ts)
    ]

    continuation_clean = clean_words("input/vuong_dau_go_do_continuation.txt")
    continuation_ts = timestamp_words("input/vuong_dau_go_do_continuation_timestamps.json")
    if len(continuation_clean) != len(continuation_ts):
        raise RuntimeError(f"Continuation word count mismatch: clean={len(continuation_clean)} timestamps={len(continuation_ts)}")
    continuation_items = [
        {
            "text": text,
            "start": round(INTRO_DURATION + float(ts["start"]) / CONTINUATION_SPEED, 3),
            "end": round(INTRO_DURATION + float(ts["end"]) / CONTINUATION_SPEED, 3),
        }
        for text, ts in zip(continuation_clean, continuation_ts)
    ]

    groups = make_groups(intro_items, max_words=7) + make_groups(continuation_items, max_words=9)
    captions = []
    starts = []
    for index, group in enumerate(groups):
        next_start = groups[index + 1]["start"] if index + 1 < len(groups) else COMPOSITION_DURATION
        end = min(COMPOSITION_DURATION - 0.12, group["end"] + 0.22, next_start - 0.06)
        captions.append([round(group["start"], 3), round(end, 3), group["text"]])
        starts.append([round(value, 3) for value in group["starts"]])
    Path("input/vuong_dau_go_do_captions_clean_1_1x.json").write_text(
        json.dumps({"captions": captions, "captionWordStarts": starts}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return captions, starts


def write_index(captions: list[list], starts: list[list[float]]) -> None:
    captions_json = json.dumps(captions, ensure_ascii=False)
    starts_json = json.dumps(starts, ensure_ascii=False)
    html_text = f"""<!DOCTYPE html>
<html lang="vi">
  <head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Vướng đâu gỡ đó</title>
    <link rel="stylesheet" href="styles.css">
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{COMPOSITION_DURATION}" data-width="1280" data-height="720">
      <div class="grid-bg"></div>
      <div class="brand"><img src="logo1.png" alt="Anh Lập Trình"></div>

      <video id="avatar" class="clip avatar-video" src="input/vuong_dau_go_do_avatar_heygen.mp4" muted playsinline data-start="0" data-duration="{INTRO_DURATION}" data-track-index="0"></video>
      <audio id="avatar-audio" class="clip" src="input/vuong_dau_go_do_avatar_audio.mp3" data-start="0" data-duration="{INTRO_DURATION}" data-track-index="1" data-volume="1"></audio>
      <audio id="voice" class="clip" src="input/vuong_dau_go_do_continuation_heygen_1_1x.mp3" data-start="{INTRO_DURATION}" data-duration="{CONTINUATION_AUDIO_DURATION}" data-track-index="1" data-volume="1"></audio>
      <audio id="bgm" class="clip" src="assets/music/bgm-motivational.mp3" data-start="0" data-duration="{COMPOSITION_DURATION}" data-track-index="2" data-volume="0.075"></audio>

      <section id="scene-hook" class="scene clip avatar-scene" data-start="0" data-duration="{INTRO_DURATION}" data-track-index="10">
        <div class="hook-copy">
          <div class="eyebrow">HỌC TỪ VIỆC THẬT</div>
          <h1>Vướng Đâu<br><span>Gỡ Đó</span></h1>
          <p>Không học công thức chung chung. Lấy chính công việc của anh em làm đề bài.</p>
        </div>
        <div class="avatar-frame"></div>
      </section>

      <section id="scene-realwork" class="scene clip" data-start="4.08" data-duration="10.7" data-track-index="10">
        <div class="eyebrow">CÔNG VIỆC THẬT KHÔNG GIỐNG GIÁO TRÌNH</div>
        <h2>Mỗi ngành có khách hàng, dữ liệu và cách bán riêng</h2>
        <div class="industry-grid">
          <div>Excel khách hàng</div><div>Website nguồn lead</div><div>Tin nhắn chăm sóc</div><div>Quy trình lọc lead</div>
        </div>
      </section>

      <section id="scene-copy" class="scene clip split-scene" data-start="14.78" data-duration="10.8" data-track-index="10">
        <div>
          <div class="eyebrow">ĐỪNG BÊ NGUYÊN CÔNG THỨC</div>
          <h2>Cái đúng của người khác chưa chắc chạy trong việc của mình</h2>
          <p>Nghe người giỏi là cần, nhưng cuối cùng vẫn phải kiểm chứng bằng dữ liệu và khách hàng thật.</p>
        </div>
        <div class="quote-board">
          <span>Prompt copy</span>
          <span>Công thức chung</span>
          <strong>Workflow riêng</strong>
        </div>
      </section>

      <section id="scene-build" class="scene clip" data-start="25.58" data-duration="15.0" data-track-index="10">
        <div class="eyebrow">CÁCH LÀM ĐÚNG</div>
        <h2>Lấy việc thật làm trung tâm</h2>
        <div class="steps">
          <div><b>01</b><span>Ra đề bài từ công việc</span></div>
          <div><b>02</b><span>Làm phiên bản đầu tiên</span></div>
          <div><b>03</b><span>Chạy thử rồi sửa</span></div>
          <div><b>04</b><span>Tối ưu thành workflow</span></div>
        </div>
      </section>

      <section id="scene-automation" class="scene clip split-scene" data-start="40.58" data-duration="12.2" data-track-index="10">
        <div>
          <div class="eyebrow">TỰ ĐỘNG HÓA THEO Ý TƯỞNG CỦA ANH EM</div>
          <h2>Tạo công cụ cho cách tìm khách hàng của riêng mình</h2>
          <p>Dữ liệu ở đâu, quy trình ra sao, chăm sóc thế nào: anh em ra đề bài, mình hướng dẫn từng bước.</p>
        </div>
        <div class="workflow-card">
          <div>Lead</div><i></i><div>Lọc</div><i></i><div>Nhắn tin</div><i></i><div>Chăm sóc lại</div>
        </div>
      </section>

      <section id="scene-cta" class="scene clip cta-scene" data-start="52.78" data-duration="7.82" data-track-index="10">
        <div class="cta-kicker">KHÔNG CHỈ COPY PROMPT</div>
        <h2>Tự có workflow của chính mình</h2>
        <p>Làm bản đầu tiên, kiểm tra, sửa, rồi tối ưu. Vướng đâu, mình gỡ đó.</p>
      </section>

      <div id="caption-layer" class="caption-layer"></div>
      <div class="progress"><div id="progress-bar"></div></div>
    </div>

    <script src="https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"></script>
    <script>
      const DURATION = {COMPOSITION_DURATION};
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

      [["#scene-realwork",4.08],["#scene-copy",14.78],["#scene-build",25.58],["#scene-automation",40.58],["#scene-cta",52.78]].forEach(([selector, start]) => {{
        tl.from(selector, {{ opacity: 0, y: 35, duration: 0.48, ease: "power3.out" }}, start);
      }});
      tl.from(".industry-grid div", {{ opacity: 0, y: 28, scale: 0.94, duration: 0.36, stagger: 0.22, ease: "back.out(1.4)" }}, 5.2);
      tl.from(".quote-board span, .quote-board strong", {{ opacity: 0, x: 55, duration: 0.36, stagger: 0.28, ease: "power3.out" }}, 16.0);
      tl.from(".steps div", {{ opacity: 0, y: 30, duration: 0.35, stagger: 0.42, ease: "back.out(1.5)" }}, 27.0);
      tl.from(".workflow-card > *", {{ opacity: 0, scale: 0.82, duration: 0.28, stagger: 0.18, ease: "back.out(1.5)" }}, 42.0);
      tl.from("#scene-cta > *", {{ opacity: 0, y: 32, duration: 0.44, stagger: 0.22, ease: "power3.out" }}, 53.1);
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
"""
    Path("index.html").write_text(html_text, encoding="utf-8")


def write_styles() -> None:
    css = """@font-face{font-family:BeVietnam;src:url("assets/fonts/BeVietnamPro-Regular.ttf")}@font-face{font-family:BeVietnam;src:url("assets/fonts/BeVietnamPro-ExtraBold.ttf");font-weight:800}@font-face{font-family:BeVietnam;src:url("assets/fonts/BeVietnamPro-Black.ttf");font-weight:900}
*{box-sizing:border-box}html,body{margin:0;width:100%;height:100%;overflow:hidden;background:#030712;color:#fff;font-family:BeVietnam,Arial,sans-serif}#root{position:relative;width:1280px;height:720px;overflow:hidden;isolation:isolate;background:radial-gradient(circle at 84% 18%,rgba(34,211,238,.22),transparent 24%),radial-gradient(circle at 14% 82%,rgba(250,204,21,.16),transparent 26%),linear-gradient(135deg,#030712 0%,#0f172a 54%,#111827 100%)}
.grid-bg{position:absolute;inset:0;z-index:-3;background-image:linear-gradient(rgba(255,255,255,.045) 1px,transparent 1px),linear-gradient(90deg,rgba(255,255,255,.045) 1px,transparent 1px);background-size:48px 48px;transform:perspective(720px) rotateX(58deg) scale(1.65) translateY(128px);opacity:.62}.brand{position:absolute;top:24px;right:30px;z-index:70;width:150px;padding:7px 12px;border-radius:8px;background:#fff;box-shadow:0 12px 34px rgba(0,0,0,.34)}.brand img{display:block;width:100%}
.scene{position:absolute;inset:0;padding:82px 72px 146px;display:flex;flex-direction:column;justify-content:center}.eyebrow{color:#67e8f9;font-size:15px;font-weight:900;letter-spacing:2px;margin-bottom:16px}.scene h1,.scene h2{margin:0;font-weight:900;line-height:1.06;letter-spacing:0}.scene h1{font-size:83px}.scene h1 span{color:#ffd84d}.scene h2{font-size:50px;max-width:850px}.scene p{margin:20px 0 0;color:#d6e3f4;font-size:22px;line-height:1.48;max-width:735px}
.avatar-scene{padding-right:560px}.hook-copy{position:relative;z-index:12}.avatar-video{position:absolute;right:92px;top:58px;width:318px;height:566px;object-fit:cover;border-radius:22px;z-index:15;box-shadow:0 28px 90px rgba(0,0,0,.55),0 0 0 1px rgba(103,232,249,.35)}.avatar-frame{position:absolute;right:72px;top:38px;width:358px;height:606px;border:1px solid rgba(103,232,249,.42);border-radius:28px;background:linear-gradient(180deg,rgba(103,232,249,.14),rgba(250,204,21,.08));box-shadow:0 0 48px rgba(103,232,249,.18)}
.industry-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:16px;margin-top:52px}.industry-grid div{height:124px;padding:20px;border:1px solid rgba(255,255,255,.14);border-radius:8px;background:linear-gradient(180deg,rgba(255,255,255,.09),rgba(255,255,255,.035));display:flex;align-items:end;font-size:20px;font-weight:900;color:#fff;box-shadow:0 18px 40px rgba(0,0,0,.22)}
.split-scene{flex-direction:row;align-items:center;justify-content:space-between;gap:64px}.split-scene>div:first-child{width:620px}.quote-board{width:410px;display:grid;gap:16px}.quote-board span,.quote-board strong{display:block;padding:22px 26px;border-radius:8px;border:1px solid rgba(255,255,255,.14);background:rgba(255,255,255,.075);font-size:24px;font-weight:900}.quote-board span{color:#cbd5e1}.quote-board strong{color:#111827;background:#ffd84d;border-color:#ffd84d;box-shadow:0 14px 40px rgba(250,204,21,.28)}
.steps{display:grid;grid-template-columns:repeat(4,1fr);gap:18px;margin-top:62px}.steps div{min-height:170px;border-radius:8px;padding:24px 20px;background:linear-gradient(180deg,rgba(20,184,166,.18),rgba(255,255,255,.05));border:1px solid rgba(45,212,191,.35)}.steps b{display:block;color:#ffd84d;font-size:34px;margin-bottom:30px}.steps span{display:block;font-size:21px;font-weight:900;line-height:1.25}
.workflow-card{width:468px;display:flex;align-items:center;justify-content:center;gap:12px;flex-wrap:wrap}.workflow-card div{width:122px;height:80px;border-radius:8px;display:flex;align-items:center;justify-content:center;text-align:center;font-size:18px;font-weight:900;background:#101827;border:1px solid #67e8f9;color:#fff;box-shadow:0 0 28px rgba(103,232,249,.18)}.workflow-card i{width:42px;height:3px;background:linear-gradient(90deg,#67e8f9,#ffd84d)}
.cta-scene{align-items:center;text-align:center}.cta-kicker{color:#67e8f9;font-size:17px;font-weight:900;letter-spacing:2px}.cta-scene h2{font-size:72px!important;color:#ffd84d;max-width:1100px;margin-top:18px}.cta-scene p{font-size:26px;max-width:980px}
.caption-layer{position:absolute;left:0;right:0;bottom:52px;height:84px;z-index:80;display:flex;align-items:center;justify-content:center;padding:0 92px;background:radial-gradient(ellipse,rgba(0,0,0,.80),transparent 70%)}.caption{position:absolute;opacity:0;display:flex;flex-wrap:wrap;justify-content:center;gap:5px 9px;max-width:1100px;text-align:center}.caption span{display:inline-block;font-size:25px;font-weight:900;line-height:1.32;text-shadow:0 3px 10px #000;color:#fff}.progress{position:absolute;left:0;right:0;bottom:0;height:5px;background:rgba(255,255,255,.08);z-index:90}.progress div{height:100%;background:linear-gradient(90deg,#67e8f9,#ffd84d,#22c55e);transform:scaleX(0);transform-origin:left}
"""
    Path("styles.css").write_text(css, encoding="utf-8")


def main() -> None:
    captions, starts = build_captions()
    write_index(captions, starts)
    write_styles()


if __name__ == "__main__":
    main()
