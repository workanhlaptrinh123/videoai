"""Write an offline composition stylesheet with the project's font."""
from pathlib import Path
import shutil

REPO_ROOT = Path(__file__).resolve().parents[2]
FONT_STYLESHEET = "assets/fonts/be-vietnam-pro.css"
FONT_ASSETS = (
    FONT_STYLESHEET, "assets/fonts/BeVietnamPro-SemiBold.ttf", "assets/fonts/OFL-BeVietnamPro.txt",
)


def write_video_css(folder, stylesheet):
    for relative in FONT_ASSETS:
        target = folder / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO_ROOT / relative, target)
    # Some workspaces use external templates with their own font declarations.
    css = (f'@import url("{FONT_STYLESHEET}");\n{stylesheet}\n'
           'body, body * {font-family:"Be Vietnam Pro",Arial,sans-serif!important;'
           'font-weight:600!important;font-synthesis:none}\n')
    (folder / "styles.css").write_text(css, encoding="utf-8")
