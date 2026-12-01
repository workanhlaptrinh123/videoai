# -*- coding: utf-8 -*-
"""Gop exec approvals cua cac agent aid-* (tu setup/approvals.json) vao approvals dang co. Chi THEM agent chua co.
Dung: python merge_approvals.py <get.json tu 'openclaw approvals get --json'> <setup/approvals.json> <python.exe> <node.exe> <root> <ra.json>
exit 0 = co thay doi (ghi file ra), 3 = khong co gi de them, 2 = loi/khong an toan."""
import copy, json, os, re, sys
cur_p, bun_p, py, node, root, out = sys.argv[1:7]
OLD_PY = r"C:\Users\Hai Linh Computer\AppData\Local\Programs\Python\Python312\python.exe"
OLD_NODE = r"C:\Program Files\nodejs\node.exe"
OLD_ROOT = "D:\\PhongBanAI"
raw = open(cur_p, encoding="utf-8-sig").read()
i = raw.find("{")
cur = json.loads(raw[i:]) if i >= 0 else {}
doc = cur.get("file")
if not isinstance(doc, dict):
    print("X Khong doc duoc noi dung approvals hien tai (khong co truong 'file')."); sys.exit(2)
s = json.dumps(doc)
for mark in ("__OPENCLAW_REDACTED__", "***", "[redacted]", "<redacted>"):
    if mark.lower() in s.lower():
        print("X Approvals hien tai co gia tri bi che (" + mark + ") - khong ghi de duoc an toan. Lam tay theo README."); sys.exit(2)
bun = json.load(open(bun_p, encoding="utf-8-sig"))
bdef = bun.get("defaults") or {}
def fix(v):
    if isinstance(v, str):
        if v.lower() == OLD_PY.lower(): return py
        if v.lower() == OLD_NODE.lower(): return node
        if os.path.normcase(root) != os.path.normcase(OLD_ROOT):
            v = v.replace(OLD_ROOT.replace("\\", "\\\\"), re.escape(root)).replace(OLD_ROOT, root)
        return v
    if isinstance(v, dict): return {k: fix(x) for k, x in v.items()}
    if isinstance(v, list): return [fix(x) for x in v]
    return v
new = copy.deepcopy(doc)
agents = new.setdefault("agents", {})
added = []
for aid, val in (bun.get("agents") or {}).items():
    if not aid.startswith("aid-"): continue
    if aid in agents:
        print(f"! Approvals cho '{aid}' da co tren may nay - giu nguyen, khong ghi de."); continue
    e = fix(copy.deepcopy(val))
    for k in ("security", "ask", "askFallback"):
        if k not in e and k in bdef: e[k] = bdef[k]
    e.setdefault("autoAllowSkills", False)
    agents[aid] = e; added.append(aid)
    for al in e.get("allowlist", []):
        print(f"  + {aid}: cho phep {al.get('pattern')}" + (f"  (tham so: {al['argPattern']})" if al.get("argPattern") else ""))
if not added:
    print("Khong co approvals nao can them."); sys.exit(3)
json.dump(new, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("Se them approvals cho: " + ", ".join(added)); sys.exit(0)
