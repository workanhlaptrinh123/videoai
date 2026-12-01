"""Offline commands for the editor: translate Vietnamese to project changes."""
import re
import unicodedata

from pipeline import clean_text, clock, validate

TIME = r"\d{1,5}(?::\d{1,2}){0,2}(?:[.,]\d+)?"
UNIT = r"(?:\s*(?:giay|s)\b)?"
RANGE = re.compile(rf"(?:tu\s+)?({TIME}){UNIT}\s*(?:den|toi|-|–|—)\s*({TIME}){UNIT}(?![\d.,:])")
QUOTED = re.compile(r'"([^"\n]*)"|“([^”\n]*)”')
HELP = 'Thử: “Cắt từ 0 đến 0,5 giây” hoặc “Tạo video 15 giây có người dẫn giới thiệu sản phẩm này”.'


def plain(value):
    value = unicodedata.normalize("NFD", value.casefold().replace("đ", "d"))
    return " ".join("".join(c for c in value if not unicodedata.combining(c)).split())


def seconds(value):
    total = 0
    for part in value.replace(",", ".").split(":"):
        total = total * 60 + float(part)
    return total


def timed(a, b, duration):
    a, b = clock(a, duration), clock(b, duration)
    if round(b-a, 3) < .1:
        raise ValueError("Khoảng thời gian phải dài ít nhất 0,1 giây.")
    return a, b


def time_range(intent, duration, *, default=None):
    hit = RANGE.search(intent)
    if hit:
        return timed(*map(seconds, hit.groups()), duration)
    hit = re.search(rf"\b({TIME})\s*(?:giay|s)\s+(dau|cuoi)\b|\b(dau|cuoi)\s+({TIME}){UNIT}", intent)
    if hit:
        length = seconds(hit[1] or hit[4])
        return timed(0, length, duration) if (hit[2] or hit[3]) == "dau" else timed(duration-length, duration, duration)
    if default is not None and not re.search(r"\b(tu|den|toi|giay)\b", intent):
        return default
    raise ValueError("Ghi khoảng thời gian theo video gốc, ví dụ: từ 0 đến 2,5 giây.")


def change_range(rows, a, b, keep):
    result = []
    for row in rows:
        if row["end"] <= a or row["start"] >= b:
            result.append(row)
            continue
        if round(a-row["start"], 3) >= .1:
            result.append({**row, "end": a})
        if round(row["end"]-b, 3) >= .1:
            result.append({**row, "start": b})
    return [*result, dict(start=a, end=b, keep=keep, reason="Lệnh chat")]


def replace_interval(rows, a, b, item):
    result = []
    for row in rows:
        if row["end"] <= a or row["start"] >= b:
            result.append(row)
            continue
        # Existing b-roll plays from its first frame, so don't split its source
        # without a separate media offset. Keep this action explicit instead.
        if "asset" in row:
            raise ValueError("Khoảng này đã có cảnh trám. Xóa cảnh cũ hoặc chọn khoảng khác.")
        if round(a-row["start"], 3) >= .03:
            result.append({**row, "end": a})
        if round(row["end"]-b, 3) >= .03:
            result.append({**row, "start": b})
    return [*result, item]


def placement(intent, fallback="bottom-right"):
    if "giua" in intent:
        return "center"
    y = "top" if "tren" in intent else "bottom"
    if "trai" in intent or "phai" in intent or "goc" in intent or "tren" in intent or "duoi" in intent:
        return y + ("-left" if "trai" in intent else "-right")
    return fallback


def parse(project, text):
    """Return edited project or a named task. No files or processes here."""
    text = clean_text(text, 700)
    if not text:
        raise ValueError("Nhập lệnh trước khi bấm gửi.")
    quote = QUOTED.search(text)
    value = (quote[1] if quote[1] is not None else quote[2]) if quote else None
    intent = plain(QUOTED.sub(" ", text))
    intent = re.sub(r"^(?:hay|em|anh|lam on|cho anh)\s+", "", intent)
    if re.search(r"\b(?:dung|khong)\s+(?:cat|bo|giu|them|dat|chen|zoom|xoa|tach)\b", intent):
        raise ValueError("Hãy ghi thao tác muốn thực hiện. " + HELP)
    if re.search(r"(?:;|\b(?:roi|va)\s+(?:them|dat|chen|zoom|cat|giu|tach)\b)", intent):
        raise ValueError("Gửi từng thao tác một để dễ kiểm tra kết quả.")
    d = project["source"]["duration"]
    patch, message = {}, ""

    if re.fullmatch(r"(?:tao(?: lai)? (?:ban dung|ban nhap)(?: tu dong)?|tu dong dung(?: video)?|dung(?: video)? tu dong)[.! ]*", intent):
        return "analyze", "all"
    if re.search(r"^(?:cat|bo|xoa)\b.*\b(?:khoang lang|tu dem|cum lap|cau lap|noi lap|noi vap)\b", intent):
        return "analyze", "segments"
    if re.fullmatch(r"(?:tao|them|lam) phu de(?: tu dong)?[.! ]*", intent):
        return "analyze", "captions"
    if re.fullmatch(r"(?:xuat|render|tai) (?:video|mp4)(?: mp4)?[.! ]*", intent):
        return "render", None
    if re.search(r"^tach nen\b.*\b(?:nguoi noi|nguoi dan)\b", intent):
        if not project.get("presenter"):
            raise ValueError("Hãy nhập và đặt video người nói trước.")
        return "matte", project["presenter"]["asset"]
    if re.search(r"^(?:bo|an|xoa)\s+(?:lop\s+)?(?:nguoi noi|nguoi dan)\b", intent):
        patch["presenter"] = None
        message = "Đã bỏ lớp người nói khỏi bản dựng. Video nhập vẫn còn trong dự án."
    elif re.search(r"^(?:dat|chen|ghep|doi|di chuyen)\b.*\b(?:nguoi noi|nguoi dan|mat nguoi)\b", intent):
        existing = project.get("presenter")
        asset = next((a for a in reversed(project["assets"]) if a["kind"] == "presenter"
                      and (not existing or a["id"] == existing["asset"])), None)
        if not asset:
            raise ValueError("Bấm Nhập video người nói rồi gửi lại lệnh.")
        default = (existing["start"], existing["end"]) if existing else (0, min(d, asset["duration"]))
        a, b = time_range(intent, d, default=default)
        voice = existing["voice"] if existing else bool(asset.get("hasAudio"))
        patch["presenter"] = dict(asset=asset["id"], start=a, end=b,
                                  position=placement(intent, existing["position"] if existing else "bottom-right"),
                                  voice=voice, transparent=bool(existing and existing["transparent"]))
        message = f"Đã ghép người nói từ {a:g} đến {b:g} giây."
    elif re.search(r"^(?:cat|bo|giu)(?:\s+(?:lai|di))?(?:\s+(?:doan|phan|video))?\s+(?=(?:tu|dau|cuoi)\s|\d)", intent):
        a, b = time_range(intent, d)
        keep = intent.startswith("giu")
        patch["segments"] = change_range(project["segments"], a, b, keep)
        message = f"Đã đánh dấu {'giữ' if keep else 'cắt'} từ {a:g} đến {b:g} giây."
    else:
        cue = re.match(r"^(?:them|chen|dat|doi)\s+(phu de|chu nhan|tieu de|do hoa|chu|canh tram)\b", intent)
        zoom = re.match(r"^(?:(?:them|dat)\s+)?zoom\b", intent)
        if cue or zoom:
            a, b = time_range(intent, d)
            item = dict(start=a, end=b)
            if zoom:
                layer, label = "zooms", "zoom"
                magnification = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:x|lan)\b", intent)
                item["scale"] = seconds(magnification[1]) if magnification else 1.10
            elif cue[1] == "canh tram":
                layer, label = "brolls", "cảnh trám"
                assets = [asset for asset in project["assets"] if asset["kind"] != "presenter"]
                if value:
                    assets = [asset for asset in assets if plain(asset["name"]) == plain(value)]
                if not assets:
                    raise ValueError("Chưa thấy ảnh/video cảnh trám đó. Hãy nhập tệp trước.")
                asset = assets[-1]
                if asset["kind"] == "video":
                    item["end"] = round(min(b, a+asset["duration"]), 3)
                item["asset"] = asset["id"]
            else:
                layer, label = {"phu de": ("captions", "phụ đề"), "do hoa": ("graphics", "đồ họa")}.get(cue[1], ("titles", "chữ nhấn"))
                if not value or not value.strip():
                    raise ValueError('Đặt nội dung trong ngoặc kép, ví dụ: Thêm chữ nhấn "Đá tự nhiên" từ 0 đến 2.')
                item["text"] = value
            patch[layer] = replace_interval(project[layer], a, item["end"], item)
            message = f"Đã đặt {label} từ {a:g} đến {item['end']:g} giây."

    if not message:
        raise ValueError("Chưa hiểu lệnh đó. " + HELP)
    return "save", (validate({**project, **patch}, project), message)
