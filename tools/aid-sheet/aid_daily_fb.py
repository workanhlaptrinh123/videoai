# -*- coding: utf-8 -*-
"""Lich dang Facebook hang ngay 17:00 (Asia/Ho_Chi_Minh) - moi ngay TOI DA 1 bai.
Chay boi Windows Task Scheduler "PhongBanAI-FB-Daily" (17:00 hang ngay, tai khoan nguoi dung).
- Lay dong CU NHAT (so dong nho nhat) co cot Facebook = PD tren Sheet (khong bao gio dang PA).
- Dang qua aid_publish.py post --row N --channel facebook (giu nguyen tieu de/caption);
  aid_publish.py tu ghi POSTED + Link bai, hoac ERROR + Ghi chu.
- Neu dat PBAI_TG_CHAT_ID, bao ket qua ve Telegram qua bot da cau hinh.
- Khong co dong PD: gui "Hom nay khong co bai PD de dang".
Tam dung: tao file state/FB_DAILY_PAUSE (xem PAUSE_FILE) hoac `schtasks /Change /TN PhongBanAI-FB-Daily /DISABLE`.
CANH BAO: VPS cung dang dang 17h len cung fanpage -> tren may nay giu file PAUSE cho toi khi lich VPS da tat.
Nhat ky: state/fb_daily.log

  python aid_daily_fb.py --dry-run [--notify]   # chi xem se chon dong nao, KHONG dang, KHONG ghi Sheet
  python aid_daily_fb.py                        # chay that (timer goi)
"""
import argparse, datetime, json, os, subprocess, sys
from pathlib import Path
from zoneinfo import ZoneInfo

if sys.stdout is not None:
    sys.stdout.reconfigure(encoding="utf-8")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import aid_sheet  # noqa

# python.exe cung thu muc voi python dang chay (pythonw.exe -> python.exe), de chay aid_publish.py khong hien cua so
PY = os.path.join(os.path.dirname(sys.executable), "python.exe") if os.name == "nt" else sys.executable
if not os.path.isfile(PY):
    PY = sys.executable
PUBLISH = str(HERE / "aid_publish.py")
OPENCLAW_CFG = Path(os.environ.get("OPENCLAW_CONFIG_PATH") or Path.home() / ".openclaw" / "openclaw.json")
TG_ACCOUNT = "etl-ceo-bot"          # @YOUR_TELEGRAM_BOT tren may nay
TG_CHAT_ID = os.environ.get("PBAI_TG_CHAT_ID", "")
LOG_FILE = HERE / "state" / "fb_daily.log"
STATE_DIR = HERE / "state"
STATE_FILE = STATE_DIR / "fb_daily_last.json"
PAUSE_FILE = STATE_DIR / "FB_DAILY_PAUSE"
try:
    TZ = ZoneInfo("Asia/Ho_Chi_Minh")
except Exception:  # Windows khong co tzdata -> UTC+7 co dinh (Viet Nam khong doi gio mua he)
    TZ = datetime.timezone(datetime.timedelta(hours=7), "UTC+07")


def now():
    return datetime.datetime.now(TZ)


def log(msg):
    line = f"[{now():%Y-%m-%d %H:%M:%S %z}] {msg}"
    if sys.stdout is not None:
        print(line, flush=True)
    try:
        LOG_FILE.parent.mkdir(exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def _tg_token():
    """Doc token bot etl-ceo-bot tu openclaw.json (khong in ra)."""
    try:
        cfg = json.loads(OPENCLAW_CFG.read_text(encoding="utf-8-sig"))
        tok = (((cfg.get("channels") or {}).get("telegram") or {}).get("accounts") or {}).get(TG_ACCOUNT, {}).get("botToken", "")
        return tok if isinstance(tok, str) else ""
    except Exception as e:
        log(f"Khong doc duoc token Telegram tu {OPENCLAW_CFG}: {type(e).__name__}")
        return ""


def tg(text):
    try:
        import requests
        tok, chat = _tg_token(), TG_CHAT_ID
        if not tok or not chat:
            log(f"Thieu token bot {TG_ACCOUNT} hoac chat id, bo qua bao Telegram"); return False
        r = requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                          data={"chat_id": chat, "text": text, "disable_web_page_preview": "true"}, timeout=30)
        log(f"Telegram: {'OK' if r.ok else 'LOI ' + r.text[:200]}")
        return r.ok
    except Exception as e:
        log(f"Telegram loi: {e}"); return False


def pd_rows():
    w = aid_sheet.ws()
    rows = w.get_all_values()[1:]
    out = [aid_sheet.row_dict(i + 2, v) for i, v in enumerate(rows) if any(v)]
    return [d for d in out if d["facebook"].strip().upper() == "PD"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="chi xem, khong dang, khong ghi Sheet")
    ap.add_argument("--notify", action="store_true", help="dung voi --dry-run: gui ban thu len Telegram")
    a = ap.parse_args()
    today = now().strftime("%Y-%m-%d")

    if not a.dry_run and PAUSE_FILE.exists():
        log(f"Dang TAM DUNG ({PAUSE_FILE}), khong dang."); return 0

    if not a.dry_run and STATE_FILE.exists():
        st = json.loads(STATE_FILE.read_text(encoding="utf-8") or "{}")
        if st.get("date") == today:
            log(f"Hom nay {today} da chay roi ({st.get('result')}), bo qua de dam bao toi da 1 bai/ngay."); return 0

    try:
        cands = pd_rows()
    except Exception as e:
        log(f"Doc Sheet loi: {e}")
        if not a.dry_run:
            tg(f"⚠️ Lịch đăng FB 17h ({today}): không đọc được Sheet duyệt: {str(e)[:200]}")
        return 1

    if not cands:
        msg = f"📭 Lịch đăng FB 17h ({today}): Hôm nay không có bài PD để đăng. Anh đổi cột Facebook PA→PD ở dòng muốn đăng nhé."
        log("Khong co dong Facebook=PD")
        if a.dry_run:
            print(json.dumps({"dry_run": True, "paused": PAUSE_FILE.exists(), "pick": None, "pd_rows": []}, ensure_ascii=False))
            if a.notify: tg("[THỬ] " + msg)
            return 0
        tg(msg)
        STATE_DIR.mkdir(exist_ok=True)
        STATE_FILE.write_text(json.dumps({"date": today, "result": "no_pd"}), encoding="utf-8")
        return 0

    pick = min(cands, key=lambda d: d["row"])
    others = [d["row"] for d in cands if d["row"] != pick["row"]]
    if a.dry_run:
        print(json.dumps({"dry_run": True, "paused": PAUSE_FILE.exists(), "pick": {k: pick[k] for k in ("row", "title", "facebook", "link")},
                          "pd_rows": [d["row"] for d in cands]}, ensure_ascii=False, indent=1))
        if a.notify:
            tg(f"[THỬ] Lịch đăng FB 17h hằng ngày đã cài. Lần chạy tới sẽ đăng dòng {pick['row']}: \"{pick['title']}\""
               + (f" (còn chờ: dòng {', '.join(map(str, others))})" if others else "") + ". Bản thử này KHÔNG đăng gì.")
        return 0

    # Ghi state TRUOC khi dang de khong bao gio dang 2 bai/ngay (ke ca khi chay tay lan nua)
    STATE_DIR.mkdir(exist_ok=True)
    STATE_FILE.write_text(json.dumps({"date": today, "result": "posting", "row": pick["row"]}), encoding="utf-8")
    log(f"Dang dong {pick['row']}: {pick['title']}")
    p = subprocess.run([PY, PUBLISH, "post", "--row", str(pick["row"]), "--channel", "facebook"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    out = (p.stdout or "").strip().splitlines()
    log(f"aid_publish rc={p.returncode} out={out[-1] if out else ''} err={(p.stderr or '')[-300:]}")
    try:
        res = json.loads(out[-1]) if out else {}
    except Exception:
        res = {}
    if res.get("ok"):
        STATE_FILE.write_text(json.dumps({"date": today, "result": "posted", "row": pick["row"], "url": res.get("url")}), encoding="utf-8")
        tg(f"✅ Lịch FB 17h ({today}): đã đăng dòng {pick['row']} \"{pick['title']}\" lên fanpage.\n{res.get('url')}"
           + (f"\nCòn chờ đăng các ngày sau: dòng {', '.join(map(str, others))}" if others else ""))
        return 0
    err = res.get("error") or (p.stderr or "")[-300:] or "không rõ"
    STATE_FILE.write_text(json.dumps({"date": today, "result": "error", "row": pick["row"], "error": err[:300]}), encoding="utf-8")
    tg(f"❌ Lịch FB 17h ({today}): đăng dòng {pick['row']} \"{pick['title']}\" LỖI: {err[:300]}\nSheet đã ghi ERROR, mai không tự đăng lại dòng này.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
