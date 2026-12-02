"""Create a local visual asset from the narrated cue and storyboard."""
from html import escape
import re
import textwrap

from social_video import plain


def svg_text(value, x, y, *, size=52, color="#EAF5F2", weight=400, width=30, max_lines=None, mono=False):
    # SVG has no script, external resources or user-supplied markup.
    value = re.sub(r"[\x00-\x1f\ud800-\udfff\ufffe\uffff]", " ", value)
    lines = textwrap.wrap(value, width, break_on_hyphens=False, max_lines=max_lines, placeholder="…") or [""]
    family = "monospace" if mono else "'Segoe UI', Arial, sans-serif"
    spans = "".join(f'<tspan x="{x}" dy="{0 if i == 0 else round(size * 1.27)}">{escape(line)}</tspan>'
                    for i, line in enumerate(lines))
    return (f'<text x="{x}" y="{y}" font-family="{family}" font-size="{size}" '
            f'font-weight="{weight}" fill="{color}">{spans}</text>')


def rename_files():
    rows = []
    for i, source in enumerate(("IMG_4213.jpg", "IMG_4280.jpg", "IMG_4291.jpg"), 1):
        y = 542 + i * 110
        rows.extend((
            f'<rect x="117" y="{y}" width="846" height="86" rx="16" fill="#DBF1E7"/>',
            svg_text(source, 151, y+55, size=34, color="#354F4E", mono=True),
            f'<path d="M 509,{y+43} h 65 m -14,-13 l 14,13 -14,13" fill="none" stroke="#31745F" stroke-width="4"/>',
            svg_text(f"anh_{i:03}.jpg", 631, y+55, size=34, color="#12342D", weight=700, mono=True),
        ))
    return "".join((
        svg_text("Đổi tên tệp hàng loạt", 86, 310, size=92, weight=700, width=15),
        '<rect x="86" y="545" width="908" height="474" rx="30" fill="#F1F7EE"/>',
        svg_text("Thư mục ảnh", 117, 610, size=34, color="#12342D", weight=700),
        *rows,
        '<rect x="86" y="1062" width="908" height="269" rx="30" fill="#173235" stroke="#315852" stroke-width="2"/>',
        svg_text("Python", 120, 1125, size=30, color="#A8F0C7", weight=700),
        svg_text("for i, p in enumerate(files, 1):", 120, 1195, size=30, width=60, mono=True),
        svg_text('p.rename(p.with_name(f"anh_{i:03}.jpg"))', 157, 1256, size=30,
                 width=60, color="#A8F0C7", mono=True),
    ))


def general_scene(title, items, accent):
    parts = [
        svg_text(title, 86, 300, size=76, weight=700, width=21, max_lines=3),
        f'<path d="M 88,547 H 228" stroke="{accent}" stroke-width="8" stroke-linecap="round"/>',
    ]
    for i, item in enumerate(items):
        y = 623 + i * 229
        parts.extend((
            f'<rect x="86" y="{y}" width="908" height="197" rx="26" fill="#EAF5EF"/>',
            f'<circle cx="158" cy="{y+98}" r="32" fill="#173235"/>',
            svg_text(str(i+1), 149, y+110, size=29, color="#EAF5EF", weight=700),
            svg_text(item, 224, y+81, color="#163532", size=42, width=33, max_lines=2),
        ))
    return "".join(parts)


def add_illustration(directory, project, cue, visual, topic):
    """Register the SVG as an ordinary image so it works in preview and export."""
    example = plain(cue)
    if (re.search(r"\b(?:lap trinh|python)\b", plain(topic))
            and re.search(r"\b(?:tu dong hoa|doi ten|viec lap lai)\b", example)):
        art = rename_files()
    else:
        title = visual.get("illustration", {}).get("title", visual["label"])
        items = visual.get("illustration", {}).get("items") or [
            part.strip(" .,!?:;") for part in textwrap.wrap(cue, 62, break_on_hyphens=False)[:3]
        ]
        art = general_scene(title, items, visual["accent"])
    asset = dict(id="illustration", file="illustration.svg", name="Minh họa nội dung", kind="image", duration=None)
    (directory / asset["file"]).write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1920" viewBox="0 0 1080 1920">'
        '<defs><pattern id="dots" width="44" height="44" patternUnits="userSpaceOnUse">'
        '<circle cx="2" cy="2" r="1.5" fill="#487471" opacity=".36"/></pattern></defs>'
        '<rect width="1080" height="1920" fill="#0D252A"/><rect width="1080" height="1920" fill="url(#dots)"/>'
        + art + '</svg>',
        encoding="utf-8",
    )
    project["assets"].append(asset)
    return asset
