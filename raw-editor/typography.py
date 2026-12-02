"""Shared font files and rendering for editor-generated illustration assets."""
from base64 import b64encode
from functools import lru_cache
from pathlib import Path

FONT_DIR = Path(__file__).resolve().parents[1] / "assets" / "fonts"
FONT_FILE = FONT_DIR / "BeVietnamPro-SemiBold.ttf"
FONT_CSS = FONT_DIR / "be-vietnam-pro.css"
FONT_LABEL = "Be Vietnam Pro SemiBold"
ILLUSTRATION_FILE = "illustration.svg"


@lru_cache(maxsize=1)
def illustration_style():
    # SVGs displayed as images cannot load external font files.
    font_uri = "data:font/ttf;base64," + b64encode(FONT_FILE.read_bytes()).decode("ascii")
    face = FONT_CSS.read_text(encoding="utf-8").replace(FONT_FILE.name, font_uri)
    return (
        f'<style id="video-font">{face}'
        'text{font-family:"Be Vietnam Pro",Arial,sans-serif;font-weight:600;font-synthesis:none}'
        '</style>'
    ).encode("utf-8")


def embed_illustration_font(svg):
    if b'<style id="video-font">' in svg:
        return svg
    opening, end, contents = svg.partition(b">")
    return opening + end + illustration_style() + contents
