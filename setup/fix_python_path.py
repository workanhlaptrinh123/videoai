# Thay duong dan python.exe cu bang python.exe that tren may moi (chi trong D:\PhongBanAI).
# Dung: python fix_python_path.py <duong_dan_python_moi>
import os, sys, pathlib, re
OLD = r"C:\Users\Hai Linh Computer\AppData\Local\Programs\Python\Python312\python.exe"
new = sys.argv[1]
root = pathlib.Path(__file__).resolve().parent.parent
if os.path.normcase(new) == os.path.normcase(OLD):
    print("python.exe khong doi, bo qua"); sys.exit(0)
pat = re.compile(re.escape(OLD).replace(r"\\", r"(?:\\\\|\\|/)"), re.I)
def repl(m):
    s = m.group(0)
    sep = "\\\\" if "\\\\" in s else ("\\" if "\\" in s else "/")
    return new.replace("\\", sep)
EXTS = {".json",".md",".py",".js",".cjs",".mjs",".ps1",".txt",".yaml",".yml"}
skip = [root/"openclaw"/"backups", root/"openclaw"/"logs"]
n = 0
for dp, dn, fn in os.walk(root):
    if any(str(dp).lower().startswith(str(d).lower()) for d in skip): continue
    for f in fn:
        p = pathlib.Path(dp)/f
        if p.suffix.lower() not in EXTS or ".bak" in f.lower(): continue
        b = p.read_bytes()
        try: t, enc = b.decode("utf-8"), "utf-8"
        except UnicodeDecodeError: t, enc = b.decode("latin-1"), "latin-1"
        nt, k = pat.subn(repl, t)
        if k: p.write_bytes(nt.encode(enc)); n += k; print(k, p)
print("tong so cho thay:", n)
