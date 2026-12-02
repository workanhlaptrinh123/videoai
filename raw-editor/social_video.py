"""Plan editable visual beats on the source clock, without fetching media."""
import json
from pathlib import Path
import re
import textwrap
import unicodedata

TEMPLATE = json.loads((Path(__file__).resolve().parent / "templates/social-talking-head.json").read_text(encoding="utf-8"))
STYLE = TEMPLATE["id"]
KEEP_ORIGINAL = re.compile(r"\b(?:giu (?:nguyen )?(?:giong|tieng)(?: noi)? goc|giu (?:nguyen )?nguoi (?:that|dan) trong clip)\b")

# Visual direction is chosen from the subject, then stored in project.json so
# the same decision is used by the preview, renderer and later manual edits.
# The fonts intentionally have local fallbacks: a customer can render offline
# without downloading a web font.
THEMES = {
    "education": {"label": "Giáo dục", "accent": "#B8F36B", "paper": "#FFFDF2", "ink": "#15221D", "bg": "#172A2A", "titleFont": "Segoe UI", "motion": "rise", "transition": "fade", "caption": "pill"},
    "food": {"label": "Ẩm thực", "accent": "#FFB36B", "paper": "#FFF6E9", "ink": "#3A2116", "bg": "#32241F", "titleFont": "Trebuchet MS", "motion": "pop", "transition": "slide", "caption": "pill"},
    "finance": {"label": "Tài chính", "accent": "#74D6C4", "paper": "#F2FFFC", "ink": "#102A2B", "bg": "#10282A", "titleFont": "Tahoma", "motion": "slide", "transition": "wipe", "caption": "clean"},
    "health": {"label": "Sức khỏe", "accent": "#A6E4D7", "paper": "#F3FFFC", "ink": "#163331", "bg": "#17302D", "titleFont": "Segoe UI", "motion": "rise", "transition": "fade", "caption": "clean"},
    "real_estate": {"label": "Bất động sản", "accent": "#E9C77B", "paper": "#FFF9E9", "ink": "#2B2418", "bg": "#29231A", "titleFont": "Georgia", "motion": "slide", "transition": "wipe", "caption": "clean"},
    "technology": {"label": "Công nghệ", "accent": "#7DE7FF", "paper": "#F0FBFF", "ink": "#102532", "bg": "#101C2B", "titleFont": "Tahoma", "motion": "pop", "transition": "slide", "caption": "clean"},
    "beauty": {"label": "Làm đẹp", "accent": "#F1A9C7", "paper": "#FFF4F8", "ink": "#351E2B", "bg": "#30212B", "titleFont": "Georgia", "motion": "rise", "transition": "fade", "caption": "pill"},
    "fitness": {"label": "Thể thao", "accent": "#F5E66C", "paper": "#FFFDE9", "ink": "#242315", "bg": "#252719", "titleFont": "Trebuchet MS", "motion": "pop", "transition": "slide", "caption": "pill"},
    "general": {"label": "Chung", "accent": "#D9FF72", "paper": "#FFFEF6", "ink": "#111B24", "bg": "#101722", "titleFont": "Segoe UI", "motion": "slide", "transition": "fade", "caption": "pill"},
}

# A clean commerce layout is deliberately a first-class theme.  It keeps the
# presenter readable while leaving room for product cards and data visuals.
THEMES["shop"] = {"label": "Shop tre em", "accent": "#2E8BFF", "paper": "#FFFFFF", "ink": "#111111", "bg": "#FFFFFF", "titleFont": "Segoe UI", "motion": "slide", "transition": "fade", "caption": "clean"}

THEME_KEYWORDS = {
    "real_estate": r"\b(?:bat dong san|nha dat|can ho|dat nen|mua nha)\b",
    "beauty": r"\b(?:lam dep|my pham|duong da|cham soc da|trang diem)\b",
    "food": r"\b(?:am thuc|nau an|nha bep|pha che|mon an|cafe|ca phe|nha hang)\b",
    "finance": r"\b(?:tai chinh|ngan hang|tiet kiem|dau tu|bao hiem|chi tieu)\b",
    "fitness": r"\b(?:the thao|gym|chay bo|co bap|giam can|yoga)\b",
    "health": r"\b(?:suc khoe|dinh duong|tap luyen|bac si|giac ngu|stress)\b",
    "technology": r"\b(?:cong nghe|tri tue nhan tao|phan mem|app|ung dung|thiet bi|so hoa)\b",
    "education": r"\b(?:tu hoc|hoc tap|giao duc|truong hoc|ky nang|bai hoc)\b",
    "shop": r"\b(?:shop|shopee|do tre em|quan ao tre em|thoi trang tre em|cua hang thoi trang)\b",
}


def luminance(color):
    channels = [int(color[i:i+2], 16)/255 for i in (1, 3, 5)]
    return sum(w*(v/12.92 if v <= .04045 else ((v+.055)/1.055)**2.4)
               for w, v in zip((.2126, .7152, .0722), channels))


def direction_label(value, limit):
    return " ".join(value.split())[:limit] if isinstance(value, str) else ""


VISUAL_OBJECT_KINDS = {"highlight-strip", "bar-chart", "bar-chart-3d", "video-card", "rating", "price-counter", "cta-button"}


def requested_visual_objects(brief, visual=None):
    """Turn explicit visual nouns into typed objects, rather than captions.

    The renderer receives these objects as shapes/cards.  Numbers are only
    shown when the brief supplies one; otherwise the card stays illustrative
    so the model cannot invent a product claim.
    """
    raw = visual if isinstance(visual, dict) else {}
    text = plain(brief)
    found = []

    def add(at, kind, *, title="", text_value="", value=None, line=None):
        found.append((at, {"kind": kind, "title": title[:80], "text": text_value[:120],
                           "value": value, **({"line": line} if type(line) is int else {})}))

    explicit = raw.get("objects")
    if isinstance(explicit, list):
        for item in explicit[:8]:
            if not isinstance(item, dict):
                continue
            kind = item.get("kind", item.get("type"))
            if kind not in VISUAL_OBJECT_KINDS:
                continue
            value = item.get("value")
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                value = max(0, min(1000000000, value))
            elif not isinstance(value, str):
                value = None
            add(-1, kind, title=direction_label(item.get("title"), 80),
                text_value=direction_label(item.get("text"), 120), value=value,
                line=item.get("line"))

    chart3d = re.search(r"\b(?:bieu do[^.]{0,36}\b3d|blender|3d)\b", text)
    chart = re.search(r"\b(?:bieu do|cot moc|cot tang|cot phat trien|tang truong)\b", text)
    if chart3d:
        add(chart3d.start(), "bar-chart-3d", title="Tăng trưởng")
    elif chart:
        add(chart.start(), "bar-chart", title="Tăng trưởng")

    highlight = re.search(r"\b(?:nhan to xanh|to xanh|lau ngang|highlight)\b", text)
    if highlight:
        add(highlight.start(), "highlight-strip", title="Điểm nổi bật")

    card = re.search(r"\b(?:the video|o vuong diem anh|diem anh|pixel)\b", text)
    if card:
        add(card.start(), "video-card", title="Video sản phẩm")

    rating = re.search(r"\b(?:danh gia(?:\s+sao)?|sao dem so|rating|star)\b", text)
    if rating:
        number = re.search(r"(?<!\d)([0-5](?:[.,]\d)?)\s*(?:sao|/\s*5)", text[rating.start():])
        value = float(number[1].replace(",", ".")) if number else None
        add(rating.start(), "rating", title="Đánh giá", value=value)

    price = re.search(r"\bgia(?:\s+\w+){0,4}\s+(?:dem|tang)\b|\bgia xanh\b", text)
    if price:
        amount = re.search(r"(?<!\d)(\d[\d.,]*)(?:\s*(?:d|đ|k|nghin|trieu))?\b", text[price.start():])
        value = amount[1] if amount else None
        add(price.start(), "price-counter", title="Giá", value=value)

    cta = re.search(r"\b(?:nut den|o mui ten|mui ten|button)\b", text)
    if cta:
        add(cta.start(), "cta-button", title="Xem shop", text_value="Mở Shopee")

    result = []
    seen = set()
    for _, item in sorted(found, key=lambda pair: pair[0]):
        if item["kind"] not in seen:
            seen.add(item["kind"])
            result.append(item)
    return result


def visual_plan(brief="", visual=None):
    """Return a safe, renderer-ready visual direction for any topic."""
    raw = visual if isinstance(visual, dict) else {}
    text = plain(brief)
    key = raw.get("id", raw.get("theme"))
    detected = next((name for name, pattern in THEME_KEYWORDS.items() if re.search(pattern, text)), "general")
    if not isinstance(key, str) or key not in THEMES or (key == "general" and detected != "general"):
        key = detected
    result = dict(THEMES[key])
    result["id"] = key
    for field, choices in (
        ("titleFont", ("Segoe UI", "Georgia", "Trebuchet MS", "Tahoma")),
        ("transition", ("fade", "slide", "wipe")),
        ("motion", ("slide", "rise", "pop")),
    ):
        if raw.get(field) in choices:
            result[field] = raw[field]
    named_font = re.search(r"\b(?:font|phong chu|kieu chu)\s+(segoe ui|georgia|trebuchet ms|tahoma)\b", text)
    if named_font:
        result["titleFont"] = next(f for f in ("Segoe UI", "Georgia", "Trebuchet MS", "Tahoma")
                                   if f.lower() == named_font[1])
    explicit_hex = re.search(r"(?<!\w)#[a-f0-9]{6}\b", text)
    accent = explicit_hex[0] if explicit_hex else raw.get("accent")
    if (isinstance(accent, str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", accent)
            and all((luminance(accent)+.05)/(luminance(dark)+.05) >= 4.5
                    for dark in (result["ink"], result["bg"], "#101722"))):
        result["accent"] = accent.upper()
    result["closing"] = "card" if raw.get("closing") == "card" else "overlay"
    explicit_transition = re.search(r"\bchuyen canh\s+(?:kieu\s+)?(mo man|mo dan|truot nhe)\b", text)
    if explicit_transition:
        result["transition"] = {"mo man": "wipe", "mo dan": "fade", "truot nhe": "slide"}[explicit_transition[1]]
    result["sceneMood"] = direction_label(raw.get("sceneMood"), 80) or result["label"]
    result["insertIdea"] = direction_label(raw.get("insertIdea"), 140)
    illustration = raw.get("illustration")
    if isinstance(illustration, dict) and isinstance(illustration.get("items"), list):
        title = direction_label(illustration.get("title"), 55)
        items = [direction_label(item, 46) for item in illustration["items"][:3]]
        if title and len(items) >= 2 and all(items):
            result["illustration"] = dict(title=title, items=items)
    result["objects"] = requested_visual_objects(brief, raw)
    line = raw.get("insertLine")
    if type(line) is int and 1 <= line <= 45:
        result["insertLine"] = line
    if re.search(r"\b(?:nhip nhe|nhip cham|phong cach nhe nhang|it hieu ung)\b", text):
        result.update(motion="rise", closing="overlay")
        if not explicit_transition:
            result["transition"] = "fade"
    return result


def script_text(title, lines, beats, visual, *, illustrated=False):
    transition = {"fade": "mờ dần", "slide": "trượt nhẹ", "wipe": "mở màn"}[visual["transition"]]
    motion = {"slide": "trượt nhẹ", "rise": "nâng lên", "pop": "bật nhẹ"}[visual["motion"]]
    text = [title, "", "Lời thoại:", *lines, "", f'Hình ảnh: {visual["sceneMood"]}',
            f'Font: {visual["titleFont"]} / Segoe UI · Màu nhấn: {visual["accent"]} · Nền thẻ: {visual["bg"]}',
            f"Chữ nhấn: {motion} · Chuyển cảnh: {transition}"]
    if beats:
        text.append("Nhịp chữ: " + "; ".join(f'Câu {int(i)+1}: {b["label"]}' for i, b in beats.items()))
    if visual["closing"] == "card":
        text.append("Câu chốt: có thể dùng thẻ toàn màn hình.")
    if illustrated:
        text.append("Bố cục: MC ảo mở đầu, xen cảnh minh họa, rồi MC ảo chốt. Giọng và phụ đề chạy xuyên suốt.")
    elif visual["insertIdea"]:
        where = f' ở câu {visual["insertLine"]}' if "insertLine" in visual else ""
        text.append(f'Cảnh trám gợi ý{where}: {visual["insertIdea"]} (cần tư liệu).')
    return "\n".join(text) + "\n"


def scene_plan(cues, beats, visual, duration, brolls=()):
    """Describe the visual rhythm on the same clock as the generated voice."""
    plan = []
    for index, cue in cues:
        role = "hook" if index == cues[0][0] else "point"
        beat = beats.get(index)
        if beat:
            role = "takeaway" if beat.get("role") == "takeaway" else "point"
        plan.append({
            "line": index + 1,
            "start": round(cue["start"], 3),
            "end": round(min(duration, cue["end"]), 3),
            "role": role,
            "text": cue["text"],
            "visual": "illustration" if any(
                row.get("mode") != "inset" and row["start"] < cue["end"] and row["end"] > cue["start"]
                for row in brolls
            ) else "presenter",
            "transition": visual["transition"],
            "motion": visual["motion"],
        })
    return plan


def object_rows(cues, visual, duration):
    """Place typed visual objects on speech cues using the same edit clock."""
    objects = visual.get("objects", []) if isinstance(visual, dict) else []
    if not objects or not cues:
        return []
    later = cues[1:] or cues
    rows = []
    for index, item in enumerate(objects):
        line = item.get("line")
        if type(line) is int and 1 <= line <= len(cues):
            cue = cues[line-1][1]
        else:
            cue = later[min(index, len(later)-1)][1]
        start = max(0, float(cue["start"]))
        end = min(duration, max(start + 1.35, float(cue["end"]) + .35))
        if end <= start:
            continue
        row = {"start": round(start, 3), "end": round(end, 3),
               "kind": item["kind"], "title": item.get("title", ""),
               "text": item.get("text", ""), "value": item.get("value")}
        rows.append(row)
    return rows


def plain(value):
    return " ".join("".join(ch for ch in unicodedata.normalize("NFD", value.casefold().replace("đ", "d"))
                             if not unicodedata.combining(ch)).split())


def use_original(brief):
    return bool(KEEP_ORIGINAL.search(plain(brief)))


def opted_out(brief, terms):
    return bool(re.search(r"\b(?:khong|bo)\s+(?:can\s+|them\s+)?(?:" + terms + r")\b", brief))


def label(text):
    for clause in re.split(r"[,;:]", text):
        phrase = plain(clause).strip(" .!?…")
        if phrase and phrase not in ("chang han", "vi du", "vay nen", "noi cach khac",
                                     "tom lai", "chot lai", "thu nhe", "thu nhe anh", "cam on"):
            return textwrap.shorten(clause.strip().rstrip("."), width=46, placeholder="…")
    return ""


def apply(project, cues, *, headline="", beats=None, brief="", theme=None):
    """Write the plan into the layers that the editor and exporter both use."""
    if not cues:
        return
    brief = plain(brief)
    content = brief or " ".join(cue["text"] for _, cue in cues[:12])
    project["theme"] = visual_plan(content, theme or project.get("theme"))
    calm = bool(re.search(r"\b(?:nhip nhe(?: nhang)?|nhip cham|phong cach nhe nhang|it hieu ung)\b", brief))
    cfg = TEMPLATE["calm" if calm else "rhythm"]
    no_text = opted_out(brief, "chu nhan|do hoa|tieu de")
    no_zoom = opted_out(brief, "zoom")
    project["style"] = STYLE
    project["socialSound"] = not calm and not opted_out(brief, "sfx|tieng hieu ung|hieu ung am thanh")
    duration = project["source"]["duration"]
    illustrated = [row for row in project["brolls"] if row.get("mode") != "inset"] if project.get("generated") else []
    project["scenePlan"] = scene_plan(cues, beats or {}, project["theme"], duration, illustrated)
    project["visualObjects"] = object_rows(cues, project["theme"], duration)
    kept = [row for row in project["segments"] if row["keep"]]
    start = max(kept[0]["start"], cues[0][1]["start"])
    intro_end = min(duration, round(start+cfg["hookSeconds"], 3),
                    min((row["start"] for row in illustrated), default=duration))
    opening = label(headline or cues[0][1]["text"])
    project["titles"] = ([dict(start=start, end=intro_end, text=opening)]
                         if opening and not no_text and intro_end-start >= .1 else [])
    project["graphics"], project["zooms"] = [], []

    # Prefer new clauses and explicit takeaways; avoid duplicating a title or
    # forcing a CTA into supplied dialogue that does not have one.
    beats = beats or {}
    seen = {plain(opening)}
    marks = []
    closing_index = None
    if project["theme"]["closing"] == "card":
        options = [i for i, cue in cues[1:] if i in beats and label(beats[i]["label"])
                   and max(intro_end, duration*.55) <= cue["start"] <= duration-1.25]
        closing_index = next((i for i in reversed(options) if beats[i]["role"] == "takeaway"),
                             options[-1] if options else None)
    for index, cue in cues[1:]:
        at = cue["start"]
        if at < intro_end or duration-at < .9:
            continue
        model_beat = beats.get(index)
        phrase = plain(cue["text"])
        is_takeaway = index == closing_index or at > duration*.60 and (
            (model_beat and model_beat["role"] == "takeaway")
            or re.search(r"^(?:tom lai|chot lai|nho rang|hay thu|thu ngay|bat dau|dieu quan trong)\b", phrase)
        )
        if beats and not model_beat and not is_takeaway:
            continue
        text = label(model_beat["label"] if model_beat else cue["text"])
        if text and plain(text) not in seen:
            marks.append((at, text, bool(is_takeaway), model_beat is not None, cue["end"]))
            seen.add(plain(text))
    gap = max(cfg["minBeatGap"], duration/8)
    capacity = min(cfg["maxHighlights"], max(1, int(duration/3)))
    chosen = []
    for mark in sorted(marks, key=lambda row: (not row[2], not row[3], row[0])):
        if len(chosen) < capacity and all(abs(mark[0]-other[0]) >= gap for other in chosen):
            chosen.append(mark)
    chosen.sort()
    for i, (at, text, takeaway, _, cue_end) in enumerate(chosen):
        if not no_text:
            hold = cfg["takeawaySeconds" if takeaway else "highlightSeconds"]
            if takeaway:
                hold = max(hold, min(4.2, cue_end-at+.8))
            next_at = chosen[i+1][0] if i+1 < len(chosen) else duration
            if takeaway:
                end = min(duration, round(at+hold, 3), next_at)
            else:
                # A point should leave room for the next idea instead of
                # staying on screen until the video ends.
                natural_end = max(at+1.4, min(at+hold, cue_end+.45))
                end = min(duration, round(natural_end, 3), next_at)
            if any(row["start"] <= at < row["end"] for row in illustrated):
                continue
            end = min(end, min((row["start"] for row in illustrated if row["start"] > at), default=duration))
            if end-at < .1:
                continue
            card = takeaway and project["theme"]["closing"] == "card" and end-at >= 1.25 and not any(
                row["start"] < end and row["end"] > at for row in project["brolls"])
            project["graphics"].append(dict(start=at, end=end, text=text,
                                            mode="card" if card else "takeaway" if takeaway else "point"))

    if not no_zoom:
        # Let the original shot breathe. Move the camera at a selected idea,
        # once per stretch of speech, rather than at periodic timestamps.
        last = -cfg["zoomGap"]
        for at, _, takeaway, _, cue_end in chosen:
            if at-last < cfg["zoomGap"]:
                continue
            end = min(duration, round(max(at+1.6, min(at+3.1, cue_end+.28)), 3))
            if end-at < 1.1 or any(row["start"] < end and row["end"] > at for row in project["brolls"]):
                continue
            scales = cfg["closeups"]
            project["zooms"].append(dict(start=at, end=end, scale=scales[-1] if takeaway else scales[0]))
            last = at


def illustration_window(cues, duration, visual):
    """Reserve the opening and close for the presenter, including short scripts."""
    config = TEMPLATE["broll"]
    edge = min(2, duration*.22)
    limit = duration-edge
    if len(cues) >= 3 and cues[-1][1]["start"] >= duration*.52:
        limit = min(limit, cues[-1][1]["start"])
    length = min(duration*config["maxShare"], config["maxSeconds"], limit-edge)
    middle = (duration-length)/2
    candidates = [(i, cue) for i, cue in cues[1:-1] if edge <= cue["start"] <= limit-min(1.1, length)]
    target = min(candidates, key=lambda row: (row[0]+1 != visual.get("insertLine"),
                                              abs(row[1]["start"]-middle)), default=None)
    start = target[1]["start"] if target else max(edge, min(middle, limit-length))
    end = min(limit, start+length)
    selected = target or max(cues, key=lambda row: min(end, row[1]["end"])-max(start, row[1]["start"]),
                             default=None)
    return round(start, 3), round(end, 3), selected
