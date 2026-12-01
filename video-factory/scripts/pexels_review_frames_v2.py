# -*- coding: utf-8 -*-
"""Chuan bi bang chung QA TRUOC RENDER cho footage Pexels (Anh yeu cau 23/10/2026).

- Trich 3 khung hinh / footage (dau - giua - cuoi doan du kien dung) bang ffmpeg.
- Ghep 1 dai 3 khung / canh va 1 contact sheet tong (moi hang = 1 canh) de aid-qa MO BANG read.
- Ghi lai pexels-sources.json: job_id/version DUNG job cua Dieu phoi, duong dan anh review,
  khoi license theo quy tac Pexels License da duoc Anh duyet (khong can tra cuu web).

Dung:
  /root/PhongBanAI/.venv/bin/python scripts/pexels_review_frames.py --manifest <.../pexels-sources.json> --job-id <job_id> --version <vN>
In ra JSON tom tat; exit 0 khi du anh cho moi canh.
"""
import argparse, json, os, shutil, subprocess, sys
from pathlib import Path
from production_cache import Cache, sha, copy_asset

FFMPEG = r"C:\PhongBanAI\tools\ffmpeg\ffmpeg.exe"  # laptop port 28/10/2026 (VPS3 version with shared cache)
LICENSE_RULE = {
    "name": "Pexels License",
    "url": "https://www.pexels.com/license/",
    "summary": [
        "Mien phi, dung cho ca muc dich thuong mai; khong bat buoc ghi nguon (attribution).",
        "Duoc chinh sua, cat ghep.",
        "KHONG ban lai ban sao nguyen goc chua chinh sua (vd ban stock, poster, ban in).",
        "KHONG ngu y nguoi/thuong hieu trong footage xac nhan hay bao tro san pham.",
        "KHONG the hien nguoi/thuong hieu nhan dien duoc theo cach xau, phan cam hay xuc pham.",
    ],
    "terms_basis": "Tom tat Pexels License do Anh cung cap va duyet ngay 23/10/2026 (dung lam quy tac QA, khong can tra cuu web).",
    "terms_live_verification": "NOT_REQUIRED (quy tac thuong truc cua Anh 23/10/2026)",
}


def ff(*args):
    exe = FFMPEG if os.path.isfile(FFMPEG) else (shutil.which("ffmpeg") or "ffmpeg")
    p = subprocess.run([exe, "-hide_banner", "-loglevel", "error", "-threads", "1", "-filter_threads", "1", "-filter_complex_threads", "1", "-y", *args], capture_output=True, text=True, timeout=60)
    if p.returncode != 0:
        raise RuntimeError(p.stderr[-400:])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--job-id", required=True)
    ap.add_argument("--version", required=True)
    a = ap.parse_args()
    mp = Path(a.manifest).resolve()
    m = json.loads(mp.read_text(encoding="utf-8-sig"))
    review = mp.parent / "review"
    review.mkdir(exist_ok=True)

    old_id, old_ver = m.get("job_id"), m.get("version")
    if (old_id, old_ver) != (a.job_id, a.version):
        m["source_prep_ref"] = {"previous_job_id": old_id, "previous_version": old_ver,
                                "note": "Manifest chuan bi nguon da duoc gan lai dung job/version san xuat."}
    m["job_id"], m["version"] = a.job_id, a.version
    lic = dict(m.get("license") or {})
    lic.update(LICENSE_RULE)
    m["license"] = lic

    strips, out = [], []
    cache = Cache()
    for c in m.get("candidates", []):
        n = c.get("scene")
        src = Path(c["file_path"])
        seg = float(c.get("planned_trim_seconds") or c.get("timeline_seconds") or 3)
        try:
            dur = float(((c.get("ffprobe") or {}).get("format") or {}).get("duration") or seg)
        except Exception:
            dur = seg
        seg = max(0.5, min(seg, dur))
        offset = float(c.get("media_start", 0))
        if offset < 0 or offset + seg > dur + .05:
            raise ValueError("Review segment outside source duration")
        source_hash = sha(src)
        frames = []
        for k, frac in enumerate((0.1, 0.5, 0.9), 1):
            t = round(offset + seg * frac, 2)
            f = review / f"scene_{n:02d}_pexels_{c.get('pexels_id')}_f{k}_{t:.2f}s.jpg"
            def build_frame(work):
                ff("-ss", str(t), "-i", str(src), "-frames:v", "1", "-vf", "scale=360:640:force_original_aspect_ratio=decrease,pad=360:640:(ow-iw)/2:(oh-ih)/2", "-q:v", "3", str(work / "frame.jpg"))
                return {}
            cached, _, _ = cache.get("review-frame-v1", [source_hash, t, "360x640"], build_frame)
            copy_asset(cached / "frame.jpg", f)
            frames.append({"time_s": t, "path": str(f)})
        strip = review / f"scene_{n:02d}_strip.jpg"
        ff(*sum((["-i", fr["path"]] for fr in frames), []), "-filter_complex", "hstack=inputs=3", "-q:v", "3", str(strip))
        strips.append(strip)
        c["review_frames"] = frames
        c["review_strip"] = str(strip)
        c["visual_qa"] = "READY_FOR_QA: da trich 3 khung (dau/giua/cuoi doan du kien dung); aid-qa mo review_strip/contact sheet de ket luan"
        out.append({"scene": n, "pexels_id": c.get("pexels_id"), "frames": len(frames), "strip": str(strip)})

    sheet = mp.parent / "pexels-review-contact-sheet.jpg"
    if strips:
        if len(strips) == 1:
            shutil.copyfile(strips[0], sheet)
        else:
            ff(*sum((["-i", str(s)] for s in strips), []), "-filter_complex", f"vstack=inputs={len(strips)}", "-q:v", "3", str(sheet))
    m["review_contact_sheet"] = str(sheet)
    m["review_contact_sheet_layout"] = "Moi hang = 1 canh (theo thu tu scene), 3 khung trai->phai = 10%/50%/90% doan du kien dung"
    m["status"] = "SOURCES_READY_FOR_PRE_RENDER_QA"
    mp.write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": True, "manifest": str(mp), "job_id": a.job_id, "version": a.version,
                      "contact_sheet": str(sheet), "scenes": out}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
