# -*- coding: utf-8 -*-
"""Tu dong dang moi 5 phut (Task Scheduler "PhongBanAI-AutoPost-5m", tai khoan nguoi dung, chay an).
Moi lan chay: TOI DA 1 dong Facebook=PD va TOI DA 1 dong YouTube=PD (dong cu nhat truoc),
dang qua aid_publish.py post (co khoa publish.lock, tu ghi POSTED + Link bai / ERROR). Khong bao gio dang PA/POSTED.
- YouTube: toi da 6 video/ngay (gio Viet Nam); gap quotaExceeded/uploadLimitExceeded -> nghi YouTube het ngay
  (tra cot YouTube ve PD vi Anh da duyet, lan sau dang tiep).
- Moi dong/kenh toi da 3 lan thu; qua 3 lan -> bo qua dong do va bao Anh.
- Neu dat PBAI_TG_CHAT_ID, bao ket qua qua tai khoan Telegram da cau hinh.
- Tam dung: tao file state/AUTOPOST_PAUSE (xoa file de chay lai) hoac `schtasks /Change /TN PhongBanAI-AutoPost-5m /DISABLE`.
Nhat ky: C:/PhongBanAI/state/autopost.log ; trang thai: C:/PhongBanAI/state/autopost_state.json

  python aid_autopost.py --dry-run     # chi liet ke se dang dong nao, KHONG dang, KHONG ghi Sheet/state, KHONG nhan tin
  python aid_autopost.py               # chay that (Task Scheduler goi)
"""
import argparse, datetime, json, os, subprocess, sys
from pathlib import Path

if sys.stdout is not None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import aid_sheet  # noqa
import aid_daily_fb as daily  # dung lai _tg_token / TZ / TG_CHAT_ID (khong chay main)

PY = os.path.join(os.path.dirname(sys.executable), "python.exe") if os.name == "nt" else sys.executable
if not os.path.isfile(PY):
    PY = sys.executable
PUBLISH = str(HERE / "aid_publish.py")
STATE_DIR = Path(r"C:\PhongBanAI\state")
LOG_FILE = STATE_DIR / "autopost.log"
STATE_FILE = STATE_DIR / "autopost_state.json"
RUN_LOCK = STATE_DIR / "autopost.run.lock"
PAUSE_FILE = HERE / "state" / "AUTOPOST_PAUSE"
YT_DAILY_MAX = 6
MAX_ATTEMPTS = 3
CHANNELS = (("facebook", "FB", 4), ("youtube", "YT", 5))
QUOTA_MARKERS = ("quotaexceeded", "uploadlimitexceeded", "dailylimitexceeded")


def now():
    return datetime.datetime.now(daily.TZ)


def log(msg, dry=False):
    line = f"[{now():%Y-%m-%d %H:%M:%S %z}]{' [dry-run]' if dry else ''} {msg}"
    if sys.stdout is not None:
        print(line, flush=True)
    try:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def tg(text):
    try:
        import requests
        tok = daily._tg_token()
        if not tok:
            log("Thieu token etl-ceo-bot, bo qua bao Telegram"); return False
        r = requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                          data={"chat_id": daily.TG_CHAT_ID, "text": text, "disable_web_page_preview": "true"}, timeout=30)
        log(f"Telegram: {'OK' if r.ok else 'LOI HTTP %s' % r.status_code}")
        return r.ok
    except Exception as e:
        log(f"Telegram loi: {type(e).__name__}"); return False


def load_state():
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_state(st):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, STATE_FILE)


def acquire_run_lock():
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    fh = open(RUN_LOCK, "a+")
    try:
        if os.name == "nt":
            import msvcrt
            fh.seek(0); msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return fh
    except OSError:
        fh.close(); return None


def name(ch):
    return "Facebook" if ch == "facebook" else "YouTube"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    dry = ap.parse_args().dry_run
    today = now().strftime("%Y-%m-%d")

    if PAUSE_FILE.exists() and not dry:
        log(f"TAM DUNG ({PAUSE_FILE}), khong dang."); return 0
    lk = None
    if not dry:
        lk = acquire_run_lock()
        if lk is None:
            log("Lan chay truoc chua xong -> bo qua"); return 0

    st = load_state()
    if st.get("yt_date") != today:
        st["yt_date"], st["yt_count"], st["yt_backoff"] = today, 0, False
    st.setdefault("attempts", {})
    st.setdefault("alerted", [])

    try:
        w = aid_sheet.ws()
        rows = [aid_sheet.row_dict(i + 2, v) for i, v in enumerate(w.get_all_values()[1:]) if any(v)]
    except Exception as e:
        log(f"Doc Sheet loi: {type(e).__name__}: {str(e)[:200]}", dry)
        if lk: lk.close()
        return 1

    plan = {}
    for ch, short, col in CHANNELS:
        cands = sorted((d for d in rows if d[ch].strip().upper() == "PD"), key=lambda d: d["row"])
        skipped = [d["row"] for d in cands if st["attempts"].get(f"{ch}:{d['row']}", 0) >= MAX_ATTEMPTS]
        cands = [d for d in cands if d["row"] not in skipped]
        reason = None
        if ch == "youtube":
            if st.get("yt_backoff"):
                reason = "YouTube het quota hom nay -> nghi den mai"
            elif st.get("yt_count", 0) >= YT_DAILY_MAX:
                reason = f"Da dang {st['yt_count']}/{YT_DAILY_MAX} video YouTube hom nay"
        pick = cands[0] if (cands and not reason) else None
        plan[ch] = {"pick": pick and {"row": pick["row"], "title": pick["title"]},
                    "pd_rows": [d["row"] for d in cands], "skipped_max_attempts": skipped, "blocked": reason}

    if dry:
        out = {"dry_run": True, "paused": PAUSE_FILE.exists(), "yt_today": f"{st.get('yt_count', 0)}/{YT_DAILY_MAX}", **plan}
        log("Ke hoach: " + json.dumps(out, ensure_ascii=False), dry=True)
        return 0

    rc = 0
    try:
        for ch, short, col in CHANNELS:
            p = plan[ch]
            if p["blocked"]:
                log(f"{short}: {p['blocked']}"); continue
            if not p["pick"]:
                continue  # khong co dong PD -> im lang, khong spam moi 5 phut
            row, title = p["pick"]["row"], p["pick"]["title"]
            key = f"{ch}:{row}"
            st["attempts"][key] = st["attempts"].get(key, 0) + 1
            save_state(st)
            log(f"{short}: dang dong {row} (lan {st['attempts'][key]}/{MAX_ATTEMPTS}): {title}")
            try:
                pr = subprocess.run([PY, PUBLISH, "post", "--row", str(row), "--channel", ch],
                                    capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3000,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                lines = (pr.stdout or "").strip().splitlines()
                try:
                    res = json.loads(lines[-1]) if lines else {}
                except Exception:
                    res = {}
                err = res.get("error") or (pr.stderr or "")[-300:] or f"rc={pr.returncode}"
            except subprocess.TimeoutExpired:
                res, err = {}, "aid_publish qua thoi gian"
            if res.get("ok"):
                st["attempts"].pop(key, None)
                if ch == "youtube":
                    st["yt_count"] = st.get("yt_count", 0) + 1
                save_state(st)
                log(f"{short}: OK dong {row} -> {res.get('url')}")
                tg(f"✅ Đã đăng {name(ch)} dòng {row}: \"{title}\"\n{res.get('url')}")
                continue
            rc = 1
            log(f"{short}: LOI dong {row}: {err[:300]}")
            if ch == "youtube" and any(m in err.lower() for m in QUOTA_MARKERS):
                st["yt_backoff"] = True
                st["attempts"][key] = max(0, st["attempts"][key] - 1)  # loi quota khong tinh vao so lan thu
                save_state(st)
                try:  # aid_publish da ghi ERROR; dong nay Anh da duyet PD -> tra lai PD de mai dang tiep
                    w.update_cell(row, col, "PD")
                    log(f"YT: het quota -> tra dong {row} ve PD, nghi YouTube den het ngay")
                except Exception as e:
                    log(f"YT: khong tra lai PD duoc: {type(e).__name__}")
                tg(f"⏸ YouTube hết quota hôm nay, em tạm dừng đăng YouTube đến mai. Dòng {row} giữ PD để đăng tiếp.")
                continue
            if st["attempts"][key] >= MAX_ATTEMPTS:
                if key not in st["alerted"]:
                    st["alerted"].append(key); save_state(st)
                tg(f"❌ Đăng {name(ch)} dòng {row} \"{title}\" lỗi {MAX_ATTEMPTS} lần, em dừng thử dòng này. Lỗi: {err[:250]}")
            else:
                tg(f"❌ Đăng {name(ch)} dòng {row} \"{title}\" lỗi (lần {st['attempts'][key]}/{MAX_ATTEMPTS}): {err[:250]}")
    finally:
        save_state(st)
        if lk:
            lk.close()
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
