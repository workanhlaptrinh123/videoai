"""Dang video tu Sheet duyet (dong PD) len Facebook fanpage / YouTube.
Dung lai code C:/PhongBanAI/uploaders/facebook va C:/PhongBanAI/uploaders/youtube (doc .env cua tung project).
  python aid_publish.py check
  python aid_publish.py post --row N --channel facebook|youtube
"""
import argparse, json, os, re, subprocess, sys, tempfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import aid_sheet  # noqa
from local_video import resolve as resolve_local_video

FB = Path(r"C:/PhongBanAI/uploaders/facebook")
YT = Path(r"C:/PhongBanAI/uploaders/youtube")
COL = {"facebook": 4, "youtube": 5}  # cot D, E


def load_env(root):
    from dotenv import dotenv_values
    for k, v in dotenv_values(root / ".env").items():
        if v is not None:
            os.environ[k] = v


def fb_check():
    import requests
    load_env(FB)
    pid, tok = os.getenv("PAGE_ID", ""), os.getenv("PAGE_ACCESS_TOKEN", "")
    v = os.getenv("FACEBOOK_GRAPH_VERSION", "v19.0")
    r = requests.get(f"https://graph.facebook.com/{v}/{pid}", params={"fields": "id,name", "access_token": tok}, timeout=30)
    if not r.ok:
        return {"ok": False, "error": r.json().get("error", {}).get("message", r.text)[:300]}
    return {"ok": True, "page": r.json().get("name"), "page_id": r.json().get("id")}


def yt_creds():
    load_env(YT)
    sys.path.insert(0, str(YT / "src"))
    os.chdir(YT)
    from auth_youtube import get_youtube_credentials
    return get_youtube_credentials()


def yt_check():
    try:
        c = yt_creds()
        return {"ok": bool(c and c.valid), "privacy": os.getenv("YOUTUBE_PRIVACY_STATUS", "private")}
    except Exception as e:
        return {"ok": False, "error": str(e)[:300]}


def fetch_video(reference, dest):
    """Resolve the Sheet's local output reference; legacy Drive links remain readable."""
    if not re.match(r"^https?://", reference or ""):
        source = resolve_local_video(reference)
        return source
    m = re.search(r"id=([\w-]+)", reference) or re.search(r"/d/([\w-]+)", reference)
    if not m:
        raise RuntimeError("Khong doc duoc Drive id tu Link video cu")
    fid = m.group(1)
    p = subprocess.run([aid_sheet.RCLONE, "--config", aid_sheet.RCLONE_CONF, "backend", "copyid", "gdrive:", fid, str(dest) + os.sep],
                       capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError("Tai video tu Drive loi: " + p.stderr[-300:])
    files = [f for f in Path(dest).iterdir() if f.suffix.lower() in (".mp4", ".mov", ".m4v")]
    if not files:
        raise RuntimeError("Khong thay file video sau khi tai")
    return files[0]


LOCK_FILE = HERE / "state" / "publish.lock"
LOCK_WAIT_SEC = 40 * 60


def _acquire(lk):
    """Khoa file doc quyen (Windows: msvcrt, Linux: fcntl). Cho toi da LOCK_WAIT_SEC."""
    import time
    start = time.time()
    while True:
        try:
            if os.name == "nt":
                import msvcrt
                lk.seek(0)
                msvcrt.locking(lk.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            if time.time() - start > LOCK_WAIT_SEC:
                return False
            time.sleep(2)


def post(row, channel):
    # Khoa toan may: lich 17h va lenh "dang ngay" cua agent khong bao gio dang cung luc;
    # doc lai trang thai SAU khi giu khoa -> dong da POSTED/ERROR/PA thi tu choi (chong dang trung).
    # Luu y: khoa chi co tac dung tren 1 may (khong chan VPS + may nay cung dang).
    LOCK_FILE.parent.mkdir(exist_ok=True)
    with open(LOCK_FILE, "a+") as lk:
        if not _acquire(lk):
            print(json.dumps({"ok": False, "error": "Dang co lenh dang bai khac chay (publish.lock), thu lai sau"}, ensure_ascii=False)); return 3
        try:
            return _post_locked(row, channel)
        finally:
            if os.name == "nt":
                import msvcrt
                try:
                    lk.seek(0); msvcrt.locking(lk.fileno(), msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass


def _post_locked(row, channel):
    w = aid_sheet.ws()
    vals = w.row_values(row) + [""] * 7
    d = aid_sheet.row_dict(row, vals[:7])
    st = d[channel].strip().upper()
    if st == "POSTED":
        print(json.dumps({"ok": False, "error": f"Dong {row} kenh {channel} DA DANG (POSTED) roi, khong dang lai", "post_link": d["post_link"]}, ensure_ascii=False)); return 2
    if st != "PD":
        print(json.dumps({"ok": False, "error": f"Dong {row} kenh {channel} dang la '{d[channel]}', chi dang khi la PD"}, ensure_ascii=False)); return 2
    with tempfile.TemporaryDirectory() as tmp:
        try:
            video = fetch_video(d["link"], tmp)
            if not re.match(r"^https?://", d["link"] or ""):
                from local_video import verify_handoff
                match = re.search(r"(?:^|\s)([a-z0-9-]+) (v[0-9]{1,3})(?:\s|$)", d["note"] or "")
                if not match:
                    raise ValueError("Local video requires job/version handoff reference")
                hp = Path(aid_sheet.COORD_OUTBOX) / (match[1] + "-" + match[2] + "-handoff.json")
                h = json.loads(hp.read_text(encoding="utf-8-sig"))
                if Path(h["final_video"]).resolve() != video.resolve():
                    raise ValueError("Sheet video differs from QA handoff")
                verify_handoff(video, h)
                aid_sheet.require_video_logo(str(video))
            if channel == "facebook":
                load_env(FB)
                sys.path.insert(0, str(FB / "src"))
                from facebook_uploader import post_to_facebook
                res = post_to_facebook(d["caption"] or d["title"], str(video))
                vid = res.get("post_id") or res.get("id", "")
                url = f"https://www.facebook.com/{vid}"
            else:
                creds_ok = yt_creds()
                from upload_youtube import upload_to_youtube
                url = upload_to_youtube(str(video), d["title"], d["caption"])
        except Exception as e:
            w.update_cell(row, COL[channel], "ERROR")
            note = (d["note"] + " | " if d["note"] else "") + f"{channel} loi: {str(e)[:200]}"
            w.update_cell(row, 7, note)
            print(json.dumps({"ok": False, "error": str(e)[:500]}, ensure_ascii=False)); return 1
    w.update_cell(row, COL[channel], "POSTED")
    old = d["post_link"].strip()
    w.update_cell(row, 6, (old + "\n" if old else "") + url)
    print(json.dumps({"ok": True, "row": row, "channel": channel, "url": url}, ensure_ascii=False))
    return 0


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("check")
    p = sp.add_parser("post"); p.add_argument("--row", type=int, required=True)
    p.add_argument("--channel", choices=["facebook", "youtube"], required=True)
    a = ap.parse_args()
    if a.cmd == "check":
        print(json.dumps({"facebook": fb_check(), "youtube": yt_check()}, ensure_ascii=False)); return 0
    return post(a.row, a.channel)


if __name__ == "__main__":
    raise SystemExit(main())
