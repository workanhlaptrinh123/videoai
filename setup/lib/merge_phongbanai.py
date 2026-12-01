# -*- coding: utf-8 -*-
"""Tinh "patch" de GOP cac agent PhongBanAI (aid-*) vao OpenClaw dang co. Khong ghi vao openclaw.json.
Chi THEM khoa moi; gap trung thi dung (exit 2). Khong in token/key.
Dung: python merge_phongbanai.py --skeleton sk.json --bundle-config D:/PhongBanAI/openclaw/openclaw.json
        --root D:/PhongBanAI --tg-account etl-ceo-bot --out-patch patch.json --out-report report.json
"""
import argparse, copy, json, os, sys

ap = argparse.ArgumentParser()
ap.add_argument("--skeleton", required=True)
ap.add_argument("--bundle-config", required=True)
ap.add_argument("--root", required=True)
ap.add_argument("--state-dir", required=True)
ap.add_argument("--tg-account", default="etl-ceo-bot")
ap.add_argument("--out-patch", required=True)
ap.add_argument("--out-report", required=True)
a = ap.parse_args()

sk = json.load(open(a.skeleton, encoding="utf-8"))
b = json.load(open(a.bundle_config, encoding="utf-8-sig"))
ROOT = os.path.normpath(a.root)
OLD_ROOT = "D:\\PhongBanAI"
SRC_ACC = "etl-ceo-bot"
errors, warns, info = [], [], []

def fixroot(o):
    if isinstance(o, str):
        if os.path.normcase(ROOT) != os.path.normcase(OLD_ROOT) and o.lower().startswith(OLD_ROOT.lower()):
            return ROOT + o[len(OLD_ROOT):]
        return o
    if isinstance(o, dict): return {k: fixroot(v) for k, v in o.items()}
    if isinstance(o, list): return [fixroot(x) for x in o]
    return o

if sk.get("hasInclude"):
    errors.append("openclaw.json cua may nay dung $include (cau hinh chia nhieu file) - script khong gop tu dong duoc, can gop tay.")

# ---- 1. Agent cua PhongBanAI: chi aid-*, bo main va etl-*
b_entries = (b.get("agents") or {}).get("entries") or {}
aid_ids = [k for k in b_entries if k.startswith("aid-")]
skipped = [k for k in b_entries if not k.startswith("aid-")]
ag = sk["agents"]
t_entries = ag.get("entries")
t_list = ag.get("list")
existing_ids = []
if isinstance(t_entries, dict): existing_ids += list(t_entries.keys())
if isinstance(t_list, list): existing_ids += [x.get("id") for x in t_list if isinstance(x, dict)]
roster = bool(existing_ids)
for i in aid_ids:
    if i in existing_ids:
        errors.append(f"Trung ten agent: '{i}' da co tren may nay.")
    if os.path.isdir(os.path.join(a.state_dir, "agents", i)):
        warns.append(f"Thu muc {os.path.join(a.state_dir, 'agents', i)} da ton tai (du lieu cu cua agent cung ten?). Script khong dung toi no; agent moi dung agentDir trong {ROOT}.")

new_entries = {}
for i in aid_ids:
    e = fixroot(copy.deepcopy(b_entries[i]))
    e["workspace"] = os.path.join(ROOT, "openclaw", "workspaces", i)
    e["agentDir"] = os.path.join(ROOT, "openclaw", "agents", i, "agent")
    if not os.path.isdir(e["workspace"]):
        errors.append(f"Thieu workspace {e['workspace']} trong goi PhongBanAI.")
    new_entries[i] = e

patch = {"agents": {}}
if isinstance(t_list, list) and t_list:
    lst = copy.deepcopy(t_list)
    for i, e in new_entries.items():
        x = {"id": i}; x.update(e); lst.append(x)
    patch["agents"]["list"] = lst
    info.append("May nay dung agents.list (dang mang) - them agent vao cuoi danh sach, giu nguyen cac agent cu.")
else:
    ent = {}
    if not roster:
        # May chua khai bao agent nao: agent mac dinh ngam la 'main'. Khai bao ro 'main' de no van la mac dinh.
        ent["main"] = {}
        if not ag.get("systemAgent"):
            patch["agents"].setdefault("defaults", {})["systemAgent"] = {"agentId": "main"}
        info.append("May nay chua khai bao agent nao (chi co 'main' ngam) - them muc 'main' trong va dat agent mac dinh = main de main khong bi mat.")
    ent.update(new_entries)
    patch["agents"]["entries"] = ent

# ---- 2. Model: provider 9router + allowlist model neu may co dung allowlist
used = set()
for e in new_entries.values():
    m = e.get("model")
    if isinstance(m, str): used.add(m)
    elif isinstance(m, dict) and m.get("primary"): used.add(m["primary"])
b_prov = ((b.get("models") or {}).get("providers") or {})
for pid in sorted({m.split("/", 1)[0] for m in used if "/" in m}):
    if pid in sk.get("providers", []):
        warns.append(f"Provider model '{pid}' da co tren may nay - giu nguyen, khong ghi de. Kiem tra no co cac model: " + ", ".join(sorted(m.split('/',1)[1] for m in used if m.startswith(pid + '/'))))
    elif pid in b_prov:
        p = copy.deepcopy(b_prov[pid])
        if "apiKey" in p: p["apiKey"] = ""
        patch.setdefault("models", {}).setdefault("providers", {})[pid] = p
        info.append(f"Them provider model '{pid}' (apiKey de TRONG, phai dien).")
    else:
        warns.append(f"Khong tim thay dinh nghia provider '{pid}' trong goi.")
dmk = ag.get("defaultsModelsKeys")
if dmk is not None:
    add = {m: {} for m in sorted(used) if m not in dmk}
    if add:
        patch["agents"].setdefault("defaults", {})["models"] = add
        info.append("May nay co danh sach model cho phep (agents.defaults.models) - them: " + ", ".join(add))

# ---- 3. Telegram: tai khoan bot rieng cho aid-coordinator
tg = sk.get("telegram") or {}
acc_id = a.tg_account
b_acc = (((b.get("channels") or {}).get("telegram") or {}).get("accounts") or {}).get(SRC_ACC)
binds = copy.deepcopy(sk.get("bindings") or [])
if acc_id in (tg.get("accounts") or []):
    errors.append(f"Tai khoan Telegram '{acc_id}' da co tren may nay. Chay lai voi -TelegramAccountId <ten_khac>, vi du phongbanai-bot.")
for x in binds:
    mt = (x or {}).get("match") or {}
    if mt.get("channel") == "telegram" and mt.get("accountId") == acc_id:
        errors.append(f"Da co binding cho telegram/{acc_id} (agent {x.get('agentId')}).")
if b_acc is not None:
    acc = copy.deepcopy(b_acc)
    acc["botToken"] = ""
    acc["enabled"] = False   # bat len sau khi dien token
    acc["name"] = acc.get("name") or "Phong Ban AI"
    if tg.get("exists"):
        accs = {acc_id: acc}
        if tg.get("topLevelToken") and not tg.get("accounts"):
            # Kieu 1 bot (token o channels.telegram.botToken). Khi co "accounts", OpenClaw chi thay cac bot trong do,
            # nen them muc "default" TRONG de bot cu (dung token cap tren) van chay nhu truoc.
            accs = {"default": {}, acc_id: acc}
            info.append("Telegram may nay la kieu 1 bot (token cap tren) - them accounts.default trong de bot cu van dung token cu, khong doi gi khac.")
        elif tg.get("topLevelToken") and "default" not in (tg.get("accounts") or []):
            warns.append("Telegram co ca token cap tren lan danh sach accounts (khong co 'default') - kiem tra bot cu sau khi gop.")
        patch.setdefault("channels", {})["telegram"] = {"accounts": accs}
    else:
        patch.setdefault("channels", {})["telegram"] = {"enabled": True, "accounts": {acc_id: acc}}
        info.append("May nay chua dung Telegram - bat kenh Telegram chi voi bot cua PhongBanAI.")
    for x in (b.get("bindings") or []):
        mt = x.get("match") or {}
        if x.get("agentId") in new_entries and mt.get("channel") == "telegram" and mt.get("accountId") == SRC_ACC:
            nb = copy.deepcopy(x); nb["match"]["accountId"] = acc_id; binds.append(nb)
    patch["bindings"] = binds
    info.append(f"Them tai khoan Telegram '{acc_id}' (botToken TRONG, enabled=false) + binding -> aid-coordinator.")

# ---- 4. Zalo: khong gop tu dong (can plugin + dang nhap QR)
zb = [x for x in (b.get("bindings") or []) if (x.get("match") or {}).get("channel") == "zalouser"]
if zb:
    warns.append("Kenh Zalo (zalouser) cho aid-cskh-zalo KHONG duoc gop tu dong (can cai plugin zalouser va dang nhap QR). Agent aid-cskh-zalo van duoc them nhung chua noi kenh nao.")

rep = {"errors": errors, "warnings": warns, "info": info, "agentsToAdd": list(new_entries), "skippedBundleAgents": skipped,
       "existingAgents": existing_ids, "telegramAccount": acc_id, "strictJson": sk.get("strictJson"),
       "agentDirs": [new_entries[i]["agentDir"] for i in new_entries]}
json.dump(patch, open(a.out_patch, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
json.dump(rep, open(a.out_report, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("Agent cu tren may nay: " + (", ".join(existing_ids) if existing_ids else "(chi co 'main' ngam)"))
print("Se THEM agent: " + ", ".join(new_entries))
print("Bo qua (khong gop): " + ", ".join(skipped))
for s in info: print("  + " + s)
for s in warns: print("  ! " + s)
for s in errors: print("  X LOI: " + s)
sys.exit(2 if errors else 0)
