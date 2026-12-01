"""Create an editable PhongBanAI raw-video project for an OpenClaw agent.

The command is local-only: the source video, transcript and project JSON stay
under the raw editor jobs directory. It prints one JSON object so an agent can
store the project id and give the user the local editor URL.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "raw-editor"


def invoke(python, env, *args):
    proc = subprocess.run([str(python), str(RAW / "server.py"), *args],
                          env=env, capture_output=True, encoding="utf-8", errors="replace")
    try:
        result = json.loads(proc.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"ok": False, "error": (proc.stderr or proc.stdout).strip()[-1600:]
                or f"Raw Editor thoát với mã {proc.returncode}."}
    if proc.returncode:
        result["ok"] = False
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--video", type=Path, required=True, help="Video quay thô")
    ap.add_argument("--language", default="vi", help="vi, en hoặc auto")
    ap.add_argument("--broll", type=Path, action="append", default=[], help="Ảnh/video cảnh trám; lặp cờ này nếu cần")
    ap.add_argument("--render", action="store_true", help="Xuất MP4 ngay sau khi phân tích")
    ap.add_argument("--jobs", type=Path, help="Thư mục jobs tùy chọn")
    args = ap.parse_args()
    if not args.video.is_file():
        raise ValueError(f"Không tìm thấy video: {args.video}")
    python = RAW / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not python.is_file():
        raise ValueError("Chưa cài Raw Editor. Chạy Mo-Dung-Video-Tho.bat hoặc raw-editor/setup.ps1.")
    env = {**os.environ, "PYTHONUTF8": "1"}
    if args.jobs is not None:
        env["PBAI_RAW_JOBS"] = str(args.jobs.resolve())
    options = ["--video", str(args.video.resolve()), "--language", args.language]
    for source in args.broll:
        if not source.is_file():
            raise ValueError(f"Không tìm thấy cảnh trám: {source}")
        options.extend(["--broll", str(source.resolve())])
    result = invoke(python, env, "prepare", *options)
    if result.get("ok") and args.render:
        rendered = invoke(python, env, "render", "--project", result["id"])
        if rendered.get("ok"):
            result.update(render=rendered, output=rendered["path"])
        else:
            result.update(ok=False, error=rendered.get("error", "Không xuất được MP4."))
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        raise SystemExit(main())
    except (ValueError, OSError) as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
        raise SystemExit(1)
