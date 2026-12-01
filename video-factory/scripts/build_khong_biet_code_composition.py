#!/usr/bin/env python3
import json
import re
import subprocess
from pathlib import Path

SLUG = "khong_biet_code_tao_video_ai_hang_loat"
AUDIO = f"input/{SLUG}_heygen.mp3"
OUT = Path("output") / SLUG


def ffprobe_duration(path: str) -> float:
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", path
    ], text=True)
    return float(json.loads(out)["format"]["duration"])


def words(text: str):
    return re.findall(r"\S+", text)


def main():
    text = Path(f"input/{SLUG}.txt").read_text(encoding="utf-8").strip()
    duration = round(ffprobe_duration(AUDIO) + 0.42, 2)
    blocks = [
        (0.00, 2.45, "Không biết một dòng code nào..."),
        (2.45, 6.45, "Liệu có tự động tạo được video AI hàng loạt không?"),
        (6.45, 8.85, "Câu trả lời là: HOÀN TOÀN ĐƯỢC!"),
        (8.85, duration - 0.15, "Bỏ ngay mấy cái lý thuyết suông dài dòng đi. Bạn không cần phải là dân lập trình."),
    ]
    captions = []
    starts = []
    for start, end, cap in blocks:
        ws = words(cap)
        usable = max(0.25, end - start - 0.2)
        step = usable / max(1, len(ws))
        captions.append([round(start, 2), round(end, 2), cap])
        starts.append([round(start + 0.08 + i * step, 3) for i in range(len(ws))])
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "captions.json").write_text(json.dumps({"captions": captions, "captionWordStarts": starts}, ensure_ascii=False, indent=2), encoding="utf-8")

    Path("index.html").write_text(f'''<!DOCTYPE html>
<html lang="vi">
  <head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Không biết code vẫn tạo video AI hàng loạt</title>
    <link rel="stylesheet" href="styles.css">
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{duration}" data-width="1280" data-height="720">
      <div class="grid-bg"></div>
      <div class="orb orb-a"></div><div class="orb orb-b"></div>
      <div class="brand"><img src="logo1.png" alt="Anh Lập Trình"></div>
      <audio id="voice" class="clip" src="{AUDIO}" data-start="0" data-duration="{round(duration-0.32,2)}" data-track-index="1" data-volume="1"></audio>
      <audio id="bgm" class="clip" src="assets/music/bgm-motivational.mp3" data-start="0" data-duration="{duration}" data-track-index="2" data-volume="0.08"></audio>

      <section id="scene-hook" class="scene clip" data-start="0" data-duration="2.45" data-track-index="10">
        <div class="eyebrow">KHÔNG BIẾT CODE?</div>
        <h1>Không biết<br><span>một dòng code nào...</span></h1>
        <div class="code-card"><span>&lt;/&gt;</span><b>NO CODE</b><em>vẫn làm được</em></div>
      </section>

      <section id="scene-question" class="scene clip center" data-start="2.45" data-duration="4.0" data-track-index="10">
        <div class="eyebrow">CÂU HỎI LỚN</div>
        <h2>Tự động tạo video AI<br>hàng loạt được không?</h2>
        <div class="factory"><div></div><div></div><div></div><strong>AI VIDEO FACTORY</strong></div>
      </section>

      <section id="scene-answer" class="scene clip answer" data-start="6.45" data-duration="2.4" data-track-index="10">
        <div class="answer-badge">CÂU TRẢ LỜI LÀ</div>
        <h2>HOÀN TOÀN<br><span>ĐƯỢC!</span></h2>
      </section>

      <section id="scene-truth" class="scene clip split" data-start="8.85" data-duration="{round(duration-8.85,2)}" data-track-index="10">
        <div>
          <div class="eyebrow danger">BỎ LÝ THUYẾT SUÔNG</div>
          <h2>Bạn không cần phải là dân lập trình</h2>
          <p>Chỉ cần biết cách biến ý tưởng, transcript và template thành một quy trình sản xuất video.</p>
        </div>
        <div class="checklist">
          <div>✓ Transcript</div><div>✓ Voice AI</div><div>✓ Motion Graphics</div><div>✓ Render hàng loạt</div>
        </div>
      </section>

      <div id="caption-layer" class="caption-layer"></div>
      <div class="progress"><div id="progress-bar"></div></div>
    </div>
    <script src="https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"></script>
    <script>
      const DURATION = {duration};
      const captions = {json.dumps(captions, ensure_ascii=False)};
      const captionWordStarts = {json.dumps(starts, ensure_ascii=False)};
      const layer = document.getElementById("caption-layer");
      captions.forEach((cap, index) => {{
        const el = document.createElement("div");
        el.id = `cap-${{index}}`;
        el.className = "caption";
        const ws = cap[2].split(/\s+/);
        if (!captionWordStarts[index] || captionWordStarts[index].length !== ws.length) throw new Error(`Caption ${{index}} timestamp mismatch`);
        el.innerHTML = ws.map(w => `<span>${{w}}</span>`).join(" ");
        layer.appendChild(el);
      }});
      window.__timelines = window.__timelines || {{}};
      const tl = gsap.timeline({{ paused: true, defaults: {{ overwrite: "auto" }} }});
      tl.from(".brand", {{ opacity: 0, y: -18, duration: .4 }}, .1);
      tl.from("#scene-hook .eyebrow", {{ opacity: 0, x: -45, duration: .45 }}, .12);
      tl.from("#scene-hook h1", {{ opacity: 0, y: 42, duration: .65, ease: "expo.out" }}, .28);
      tl.from(".code-card", {{ opacity: 0, scale: .55, rotation: -8, duration: .55, ease: "back.out(1.8)" }}, .65);
      tl.from("#scene-question", {{ opacity: 0, y: 35, duration: .4 }}, 2.45);
      tl.from(".factory div", {{ opacity: 0, y: 35, duration: .28, stagger: .18, ease: "back.out(1.5)" }}, 3.15);
      tl.from("#scene-answer", {{ opacity: 0, scale: .78, duration: .35, ease: "back.out(1.8)" }}, 6.45);
      tl.from("#scene-answer span", {{ scale: .55, color: "#fff", duration: .65, ease: "elastic.out(1,.45)" }}, 7.25);
      tl.from("#scene-truth", {{ opacity: 0, x: 45, duration: .45 }}, 8.85);
      tl.from(".checklist div", {{ opacity: 0, x: 20, duration: .32, stagger: .28, ease: "back.out(1.5)" }}, 9.55);
      tl.to("#progress-bar", {{ scaleX: 1, duration: DURATION, ease: "none" }}, 0);
      captions.forEach((cap, index) => {{
        const selector = `#cap-${{index}}`;
        const ws = cap[2].split(/\s+/);
        tl.fromTo(selector, {{ opacity: 0, y: 15 }}, {{ opacity: 1, y: 0, duration: 0.12 }}, cap[0]);
        ws.forEach((w, wi) => tl.to(`${{selector}} span:nth-child(${{wi + 1}})`, {{ color: "#ffd84d", scale: 1.08, duration: 0.1 }}, captionWordStarts[index][wi]));
        tl.to(selector, {{ opacity: 0, y: -10, duration: 0.12 }}, cap[1] - 0.12);
        tl.set(selector, {{ opacity: 0 }}, cap[1]);
      }});
      window.__timelines.main = tl;
    </script>
  </body>
</html>
''', encoding="utf-8")

    Path("styles.css").write_text('''@font-face{font-family:BeVietnam;src:url("assets/fonts/BeVietnamPro-Regular.ttf")}@font-face{font-family:BeVietnam;src:url("assets/fonts/BeVietnamPro-ExtraBold.ttf");font-weight:800}@font-face{font-family:BeVietnam;src:url("assets/fonts/BeVietnamPro-Black.ttf");font-weight:900}
*{box-sizing:border-box}html,body{margin:0;width:100%;height:100%;overflow:hidden;background:#02040b;color:#fff;font-family:BeVietnam,Arial,sans-serif}#root{position:relative;width:1280px;height:720px;overflow:hidden;isolation:isolate;background:radial-gradient(circle at 82% 18%,rgba(146,61,255,.23),transparent 28%),radial-gradient(circle at 10% 85%,rgba(0,231,255,.18),transparent 32%),linear-gradient(135deg,#02040b,#071126)}
.grid-bg{position:absolute;inset:0;z-index:-3;background-image:linear-gradient(rgba(255,255,255,.04) 1px,transparent 1px),linear-gradient(90deg,rgba(255,255,255,.04) 1px,transparent 1px);background-size:50px 50px;transform:perspective(700px) rotateX(58deg) scale(1.6) translateY(120px);opacity:.65}.orb{position:absolute;border-radius:50%;filter:blur(22px);z-index:-2}.orb-a{width:360px;height:360px;right:-90px;top:-120px;background:rgba(152,64,255,.24)}.orb-b{width:310px;height:310px;left:-100px;bottom:-120px;background:rgba(0,232,255,.18)}
.brand{position:absolute;top:25px;right:34px;z-index:40;width:150px;padding:7px 12px;border-radius:10px;background:#fff;box-shadow:0 8px 28px rgba(0,0,0,.35)}.brand img{display:block;width:100%}.scene{position:absolute;inset:0;padding:82px 70px 150px;display:flex;flex-direction:column;justify-content:center}.center{align-items:center;text-align:center}.split{display:grid;grid-template-columns:1.15fr .75fr;align-items:center;gap:44px}.eyebrow{color:#70efff;font-size:16px;font-weight:900;letter-spacing:2.4px;margin-bottom:16px}.danger{color:#ff8da4}.scene h1,.scene h2{margin:0;font-weight:900;line-height:1.04}.scene h1{font-size:72px;max-width:850px}.scene h1 span,.scene h2 span{display:block;color:#ffd84d}.scene h2{font-size:58px;max-width:880px}.scene p{margin:22px 0 0;color:#cbd5e1;font-size:23px;line-height:1.45;max-width:760px}.code-card{position:absolute;right:120px;top:205px;width:290px;height:240px;border-radius:28px;border:1px solid rgba(112,239,255,.5);background:linear-gradient(145deg,rgba(11,27,54,.95),rgba(56,23,92,.8));display:flex;flex-direction:column;align-items:center;justify-content:center;box-shadow:0 0 55px rgba(112,239,255,.18)}.code-card span{font-size:56px;color:#70efff;font-weight:900}.code-card b{font-size:35px;color:#ffd84d}.code-card em{font-style:normal;color:#dbeafe;font-weight:800;margin-top:8px}.factory{margin-top:42px;width:620px;height:170px;border-radius:26px;background:rgba(255,255,255,.055);border:1px solid rgba(255,255,255,.14);display:flex;align-items:end;justify-content:center;gap:18px;padding:28px;position:relative}.factory div{width:110px;border-radius:14px 14px 0 0;background:linear-gradient(#0ed4e7,#8f5cff);box-shadow:0 0 28px rgba(14,212,231,.25)}.factory div:nth-child(1){height:72px}.factory div:nth-child(2){height:105px}.factory div:nth-child(3){height:132px}.factory strong{position:absolute;top:24px;color:#ffd84d;letter-spacing:2px}.answer{align-items:center;text-align:center}.answer-badge{padding:12px 24px;border-radius:999px;background:rgba(112,239,255,.12);border:1px solid rgba(112,239,255,.42);font-weight:900;color:#70efff;margin-bottom:18px}.answer h2{font-size:86px}.checklist{display:grid;gap:16px}.checklist div{padding:18px 20px;border-radius:16px;border:1px solid rgba(98,245,169,.42);background:rgba(98,245,169,.1);font-size:23px;font-weight:900;color:#eafff4;box-shadow:0 12px 32px rgba(0,0,0,.22)}
.caption-layer{position:absolute;left:0;right:0;bottom:42px;height:112px;z-index:50;display:flex;align-items:center;justify-content:center;padding:0 90px;background:radial-gradient(ellipse,rgba(0,0,0,.82),transparent 70%)}.caption{position:absolute;opacity:0;display:flex;flex-wrap:wrap;justify-content:center;gap:5px 9px;max-width:1100px;text-align:center}.caption span{display:inline-block;font-size:24px;font-weight:900;line-height:1.25;text-shadow:0 3px 8px #000}.progress{position:absolute;left:0;right:0;bottom:0;height:5px;background:rgba(255,255,255,.08);z-index:60}.progress div{height:100%;background:linear-gradient(90deg,#0ed4e7,#ffd84d,#8f5cff);transform:scaleX(0);transform-origin:left}
''', encoding="utf-8")
    print(f"Wrote composition duration={duration}")

if __name__ == "__main__":
    main()
