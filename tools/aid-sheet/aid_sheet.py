# -*- coding: utf-8 -*-
"""Ghi/doc Sheet "Phong Ban AI - Duyet Video" (tab aid_video).
Cot: A Tieu de | B Caption | C Ten video/local output | D Facebook | E YouTube | F Link bai | G Ghi chu
Trang thai: PA (cho duyet) -> PD (Anh duyet, duoc dang) -> POSTED / ERROR

Lenh:
  add   --title T --caption C (--video FILE.mp4 | --link L) [--fb PA] [--yt PA] [--note N]
        --video: kiem tra logo, ghi ten file vao Sheet (khong upload Drive)
  add-job --job JOB_ID [--version vN]   (= add --job JOB_ID [--version vN])
        doc handoff, ghi ten video trong output vao Sheet, upsert mot dong/job; ban sua thay the cung dong, reset duyet PA
  list --queue                                                          -> in hang doi Sheet dang cho
  upload --video FILE.mp4                                              -> lenh tuong thich cu, upload Drive (khong dung cho add-job)
  list  [--status PD] [--channel facebook|youtube]                      -> JSON cac dong
  get   --row N                                                         -> JSON 1 dong
  set   --row N [--fb X] [--yt X] [--post-link L] [--note N] [--title T] [--caption C] [--link L]
"""
import argparse, json, os, re, subprocess, sys

# Tim thu vien (gspread, google-auth...) trong C:\PhongBanAI\.venv ke ca khi chay bang python he thong:
# 1) python dang chay da co gspread -> dung luon
# 2) cung phien ban major.minor voi .venv -> them .venv\Lib\site-packages vao sys.path
# 3) khac phien ban (vd python 3.14 tren PATH) -> chay lai chinh lenh nay bang .venv\Scripts\python.exe
PB_VENV = r"C:\PhongBanAI\.venv"
PB_VENV_PY = os.path.join(PB_VENV, "Scripts", "python.exe")


def _venv_bootstrap():
    try:
        import gspread  # noqa: F401
        return
    except ImportError:
        pass
    sp = os.path.join(PB_VENV, "Lib", "site-packages")
    ver = ""
    cfg = os.path.join(PB_VENV, "pyvenv.cfg")
    if os.path.isfile(cfg):
        for line in open(cfg, encoding="utf-8", errors="ignore"):
            k, _, v = line.partition("=")
            if k.strip().lower() in ("version", "version_info"):
                ver = v.strip()
    if os.path.isdir(sp) and ver.startswith("%d.%d." % sys.version_info[:2]):
        import site
        site.addsitedir(sp)
        sys.path.remove(sp); sys.path.insert(0, sp)
        return
    if (os.path.isfile(PB_VENV_PY) and not os.environ.get("PBAI_VENV_REEXEC")
            and os.path.normcase(os.path.abspath(sys.executable)) != os.path.normcase(PB_VENV_PY)):
        env = dict(os.environ, PBAI_VENV_REEXEC="1")
        raise SystemExit(subprocess.call([PB_VENV_PY, os.path.abspath(sys.argv[0])] + sys.argv[1:], env=env))


_venv_bootstrap()
import gspread
from local_video import reference as local_reference, verify_handoff
from google.oauth2.service_account import Credentials

KEY = r"C:/PhongBanAI/secrets/googlesheetcn.json"
CONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "aid_sheet.config.json")
SHEET_ID = (json.load(open(CONFIG, encoding="utf-8")).get("sheet_id", "") if os.path.isfile(CONFIG) else "").strip()
TAB = "aid_video"
COLS = ["title", "caption", "link", "facebook", "youtube", "post_link", "note"]
RCLONE = r"C:/PhongBanAI/tools/rclone/rclone.exe"
RCLONE_CONF = r"C:/PhongBanAI/secrets/rclone.conf"
DRIVE_DIR = "gdrive,root_folder_id=1BJ3LyN2m50XCXNv8NWbeo91Dy403yJ1m:"  # legacy upload command only
LOCAL_OUTPUT = r"C:\PhongBanAI\video-factory\output"
STATUSES = {"PA", "PD", "POSTED", "ERROR"}

def ws():
    if not SHEET_ID:
        sys.exit("Chua co Sheet ID: dien sheet_id vao " + CONFIG)
    if not os.path.isfile(KEY):
        sys.exit("Chua co file key Google Sheet: " + KEY)
    creds = Credentials.from_service_account_file(KEY, scopes=["https://www.googleapis.com/auth/spreadsheets"])
    return gspread.authorize(creds).open_by_key(SHEET_ID).worksheet(TAB)

def row_dict(n, vals):
    vals = (vals + [""] * 7)[:7]
    d = dict(zip(COLS, vals)); d["row"] = n
    return d


# Offline binary logo gate. No credentials, network, or image repair here.
def require_video_logo(path):
    branding = json.loads(__import__("pathlib").Path(r"C:\PhongBanAI\video-factory\branding\default-logo.json").read_text(encoding="utf-8-sig"))
    if not branding.get("enabled", True):
        if not os.path.isfile(path):
            _fail("VIDEO_NOT_FOUND")
        return {"status": "NOT_REQUIRED", "policy_ref": "telegram:-100000000:1"}
    import importlib.util
    guard_path = r"C:\PhongBanAI\tools\video-logo\logo_guard.py"
    try:
        spec = importlib.util.spec_from_file_location("aid_logo_guard", guard_path)
        guard = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(guard)
        return guard.validate(path)
    except Exception as e:
        _fail("LOGO_GATE_REJECTED: " + str(e))

def upload(path):
    require_video_logo(path)
    if not os.path.isfile(RCLONE_CONF):
        sys.exit("Chua co rclone.conf: chay rclone config tao remote gdrive, luu vao " + RCLONE_CONF)
    if not os.path.isfile(path):
        sys.exit(f"Khong thay file video: {path}")
    name = os.path.basename(path)
    base = [RCLONE, "--config", RCLONE_CONF, "-q"]
    r = subprocess.run(base + ["copy", path, DRIVE_DIR], capture_output=True, text=True)
    if r.returncode:
        sys.exit("Upload Drive loi: " + (r.stderr or r.stdout)[-500:])
    r = subprocess.run(base + ["link", f"{DRIVE_DIR}/{name}"], capture_output=True, text=True)
    link = [l for l in r.stdout.splitlines() if l.startswith("https://")]
    if r.returncode or not link:
        sys.exit("Lay link Drive loi: " + (r.stderr or r.stdout)[-500:])
    return link[-1].strip()

def check(s):
    if s is not None and s not in STATUSES:
        sys.exit(f"Trang thai khong hop le: {s} (chi {sorted(STATUSES)})")

_LAST = {}
COORD_OUTBOX = r"C:\PhongBanAI\openclaw\workspaces\aid-coordinator\outbox"


def _fail(msg, **extra):
    _LAST["error"] = msg + ((" " + json.dumps(extra, ensure_ascii=False)) if extra else "")
    print(json.dumps(dict({"ok": False, "error": msg}, **extra), ensure_ascii=False))
    sys.exit(2)


def _drive_existing_link(path):
    """Neu file cung ten da co tren Drive (lan truoc upload xong nhung ghi Sheet loi) -> lay link, khong tai lai."""
    name = os.path.basename(path)
    base = [RCLONE, "--config", RCLONE_CONF, "-q"]
    r = subprocess.run(base + ["lsf", DRIVE_DIR, "--files-only", "--include", name], capture_output=True, text=True)
    if r.returncode or name not in [l.strip() for l in r.stdout.splitlines()]:
        return None
    # Filename alone is not binary identity. Reuse only when remote MD5 matches
    # the locally SHA256-bound, freshly inspected binary. Unsupported hash -> upload.
    import hashlib
    md5 = hashlib.md5()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            md5.update(block)
    r = subprocess.run(base + ["md5sum", f"{DRIVE_DIR}/{name}"], capture_output=True, text=True)
    hashes = [line.split()[0].lower() for line in r.stdout.splitlines() if line.split()]
    if r.returncode or hashes != [md5.hexdigest()]:
        return None
    r = subprocess.run(base + ["link", f"{DRIVE_DIR}/{name}"], capture_output=True, text=True)
    link = [l for l in r.stdout.splitlines() if l.startswith("https://")]
    return link[-1].strip() if (not r.returncode and link) else None


QUEUE = r"C:\PhongBanAI\state\sheet_queue.json"


def _queue_load():
    try:
        return json.load(open(QUEUE, encoding="utf-8-sig"))
    except (OSError, ValueError):
        return []


def _queue_save(q):
    os.makedirs(os.path.dirname(QUEUE), exist_ok=True)
    tmp = QUEUE + ".tmp"
    json.dump(q, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, QUEUE)


def add_job_safe(job, ver):
    """add_job + hang doi: loi -> ghi/cap nhat muc pending trong sheet_queue.json; thanh cong -> xoa muc."""
    import datetime
    valid = bool(job and re.fullmatch(r"[a-z0-9-]+", job) and re.fullmatch(r"v[0-9]{1,3}", ver or ""))
    try:
        add_job(job, ver)
    except SystemExit as e:
        if e.code in (0, None) or not valid:
            raise
        q = [x for x in _queue_load() if not (x.get("job_id") == job and x.get("version") == ver)]
        prev = [x for x in _queue_load() if x.get("job_id") == job and x.get("version") == ver]
        err = e.code if isinstance(e.code, str) else _LAST.get("error", "add-job exit %s" % e.code)
        q.append({"job_id": job, "version": ver, "status": "pending", "error": str(err)[-400:],
                  "attempts": (prev[0].get("attempts", 0) if prev else 0) + 1,
                  "first_failed": prev[0].get("first_failed") if prev else datetime.datetime.now().isoformat(timespec="seconds"),
                  "last_failed": datetime.datetime.now().isoformat(timespec="seconds")})
        _queue_save(q)
        if isinstance(e.code, str):
            print(json.dumps({"ok": False, "error": e.code[-400:], "queued": True}, ensure_ascii=False))
            sys.exit(2)
        raise
    except Exception as e:  # loi mang/Google API...
        if not valid:
            raise
        q = [x for x in _queue_load() if not (x.get("job_id") == job and x.get("version") == ver)]
        q.append({"job_id": job, "version": ver, "status": "pending", "error": f"{type(e).__name__}: {e}"[-400:],
                  "last_failed": datetime.datetime.now().isoformat(timespec="seconds")})
        _queue_save(q)
        print(json.dumps({"ok": False, "error": f"{type(e).__name__}: {e}"[-400:], "queued": True}, ensure_ascii=False))
        sys.exit(2)
    q = _queue_load()
    q2 = [x for x in q if not (x.get("job_id") == job and x.get("version") == ver)]
    if q2 != q:
        _queue_save(q2)


def add_job(job, ver):
    # Share the publisher lock: never replace a row while it is being posted.
    from contextlib import contextmanager
    import time
    lock_path = os.path.join(os.path.dirname(__file__), "state", "publish.lock")
    os.makedirs(os.path.dirname(lock_path), exist_ok=True)
    with open(lock_path, "a+") as lock:
        start = time.monotonic()
        while True:
            try:
                lock.seek(0)
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() - start > 60:
                    _fail("SHEET_PUBLISH_LOCK_BUSY")
                time.sleep(1)
        try:
            return _add_job_locked(job, ver)
        finally:
            lock.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_UN)


def _add_job_locked(job, ver):
    if not job or not re.fullmatch(r"[a-z0-9-]+", job) or len(job) > 80:
        _fail("job_id khong hop le (chi a-z 0-9 -)")
    if not re.fullmatch(r"v[0-9]{1,3}", ver or ""):
        _fail("version khong hop le (vd v1)")
    hp = os.path.join(COORD_OUTBOX, f"{job}-{ver}-handoff.json")
    if not os.path.isfile(hp):
        _fail("Khong thay handoff", path=hp)
    h = json.load(open(hp, encoding="utf-8-sig"))
    if h.get("job_id") != job or (h.get("version") or ver) != ver:
        _fail("handoff khong khop job_id/version", path=hp)
    title, caption = h.get("title"), h.get("caption")
    if not title or caption is None:
        cands = [h.get("source_script")] + [x for x in (h.get("artifacts") or []) if str(x).endswith("-script.json")] + [f"outbox/{job}-{ver}-script.json"]
        for c in cands:
            if not c:
                continue
            sp = c if os.path.isabs(c) else os.path.join(os.path.dirname(COORD_OUTBOX), c.replace("/", os.sep))
            if os.path.isfile(sp):
                s = json.load(open(sp, encoding="utf-8-sig"))
                title = title or s.get("title")
                caption = caption if caption is not None else s.get("caption")
                break
    video = h.get("final_video")
    if not title:
        _fail("Khong tim thay tieu de trong handoff/script")
    if not video or not os.path.isfile(video):
        _fail("Khong thay file video final_video", path=video)
    require_video_logo(video)
    note = f"{job} {ver}"
    w = ws()
    rows = [row_dict(i + 2, v) for i, v in enumerate(w.get_all_values()[1:]) if any(v)]
    try:
        video_name = local_reference(video)
        verify_handoff(video, h)
    except (ValueError, OSError) as exc:
        _fail("LOCAL_VIDEO_REJECTED: " + str(exc))
    # One exact job identity -> one stable Sheet row across revisions.
    pattern = r"(?:^|\s)" + re.escape(job) + r" (v[0-9]{1,3})(?=\s|$)"
    matches = [(d, re.search(pattern, d["note"] or "")) for d in rows]
    matches = [(d, m) for d, m in matches if m]
    if len(matches) > 1:
        _fail("MULTIPLE_JOB_ROWS_REQUIRES_REVIEW", job=job,
              rows=[d["row"] for d, _ in matches])
    link = video_name
    existing = bool(matches)
    updated = False
    if matches:
        d, match = matches[0]
        row = d["row"]
        if int(match[1][1:]) > int(ver[1:]):
            _fail("STALE_VERSION_REJECTED", row=row, current=match[1], requested=ver)
        same = (match[1] == ver and d["title"] == title and
                d["caption"] == (caption or "") and d["link"] == link)
        if same:
            print(json.dumps({"ok": True, "existing": True, "verified": True,
                              "updated": False, "row": row, "link": link,
                              "video": link, "storage": "local", "job": job,
                              "version": ver}, ensure_ascii=False))
            return
        # New binary/caption requires fresh approval. Preserve POSTED channels
        # and publication receipts: a revision must not implicitly authorize reposts.
        fb = "POSTED" if d["facebook"] == "POSTED" else "PA"
        yt = "POSTED" if d["youtube"] == "POSTED" else "PA"
        post_link = d["post_link"]
        updated = True
        w.batch_update([{"range": f"A{row}:G{row}",
                         "values": [[title, caption or "", link, fb, yt, post_link, note]]}],
                       value_input_option="RAW")
    else:
        fb, yt, post_link = "PA", "PA", ""
        r = w.append_row([title, caption or "", link, fb, yt, post_link, note],
                         value_input_option="RAW", table_range="A1:G1")
        rng = r["updates"]["updatedRange"].split("!")[1]
        row = int("".join(c for c in rng.split(":")[0] if c.isdigit()))
    got = row_dict(row, w.row_values(row))
    if not (got["title"] == title and got["link"] == link and got["note"] == note and got["facebook"] == fb and got["youtube"] == yt and got["post_link"] == post_link
            and got["caption"].strip() == (caption or "").strip()):
        _fail("Ghi xong nhung doc lai Sheet KHONG khop", row=row, video=link)
    print(json.dumps({"ok": True, "existing": existing, "updated": updated, "verified": True, "row": row, "link": link, "video": link, "storage": "local", "uploaded": False, "job": job, "version": ver}, ensure_ascii=False))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser()
    p.add_argument("cmd", choices=["add", "add-job", "list", "get", "set", "upload"])
    p.add_argument("job_pos", nargs="?", help="job_id cho add-job")
    p.add_argument("--job")
    p.add_argument("--version", default="v1")
    p.add_argument("--queue", action="store_true", help="list --queue: in hang doi ghi Sheet dang cho")
    for a in ["--title", "--caption", "--link", "--fb", "--yt", "--post-link", "--note", "--status", "--channel", "--video"]:
        p.add_argument(a)
    p.add_argument("--row", type=int)
    # Caption/ghi chu nhieu dong: doc tu file UTF-8 (lenh exec tren Windows khong duoc chua xuong dong, %, `)
    for a_ in ["--caption-file", "--note-file", "--title-file"]:
        p.add_argument(a_)
    a = p.parse_args()
    import os
    allowed = os.path.normcase(os.path.abspath(r"C:\PhongBanAI\openclaw\workspaces")) + os.sep
    for f, dst in (("caption_file", "caption"), ("note_file", "note"), ("title_file", "title")):
        fp = getattr(a, f)
        if fp:
            ap = os.path.normcase(os.path.abspath(fp))
            if not ap.startswith(allowed):
                sys.exit(f"--{f.replace('_', '-')} chi doc file trong C:\\PhongBanAI\\openclaw\\workspaces")
            with open(fp, encoding="utf-8-sig") as fh:
                setattr(a, dst, fh.read().replace("\r\n", "\n").strip("\n"))
    check(a.fb); check(a.yt); check(a.status)
    if a.cmd == "add-job" or (a.cmd == "add" and a.job):
        add_job_safe(a.job or a.job_pos, a.version)
        return
    if a.cmd == "list" and a.queue:
        print(json.dumps(_queue_load(), ensure_ascii=False, indent=1))
        return
    if a.cmd == "upload":
        if not a.video:
            sys.exit("upload can --video")
        print(json.dumps({"ok": True, "link": upload(a.video)}))
        return
    if a.cmd == "add":
        if not a.video:
            _fail("LOGO_GATE_REJECTED: link-only add cannot validate remote binary; use --video (uploaded validated binary)")
        if a.link:
            _fail("LOGO_GATE_REJECTED: do not combine --link and --video; link identity cannot be proven offline")
        require_video_logo(a.video)
        a.link = local_reference(a.video)
    w = ws()
    if a.cmd == "add":
        if not a.title or not a.link:
            sys.exit("add can --title va --video (hoac --link)")
        r = w.append_row([a.title, a.caption or "", a.link, a.fb or "PA", a.yt or "PA", "", a.note or ""],
                         value_input_option="RAW", table_range="A1:G1")
        rng = r["updates"]["updatedRange"].split("!")[1]
        print(json.dumps({"ok": True, "row": int("".join(c for c in rng.split(":")[0] if c.isdigit())), "link": a.link}))
    elif a.cmd == "list":
        rows = w.get_all_values()[1:]
        out = [row_dict(i + 2, v) for i, v in enumerate(rows) if any(v)]
        if a.status:
            chans = [a.channel] if a.channel else ["facebook", "youtube"]
            out = [d for d in out if any(d[c] == a.status for c in chans)]
        print(json.dumps(out, ensure_ascii=False, indent=1))
    elif a.cmd == "get":
        print(json.dumps(row_dict(a.row, w.row_values(a.row)), ensure_ascii=False, indent=1))
    elif a.cmd == "set":
        if not a.row or a.row < 2:
            sys.exit("set can --row >= 2")
        m = {"A": a.title, "B": a.caption, "C": a.link, "D": a.fb, "E": a.yt, "F": a.post_link, "G": a.note}
        upd = [{"range": f"{c}{a.row}", "values": [[v]]} for c, v in m.items() if v is not None]
        if not upd:
            sys.exit("Khong co gi de cap nhat")
        w.batch_update(upd, value_input_option="RAW")
        print(json.dumps(row_dict(a.row, w.row_values(a.row)), ensure_ascii=False))

if __name__ == "__main__":
    main()
