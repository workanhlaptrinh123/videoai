"""Render a checked HyperFrames workspace using the host-tested CPU profile.

Laptop port 28/10/2026: cached hyperframes@0.8.78 via node (pbai_video.hyperframes_cmd), software
capture (--no-browser-gpu: GPU capture distorted the logo before).

Production invocation must go through aid_workflow.py render (QA gate).
"""
import argparse
import json
import os
import subprocess
import time
from pathlib import Path

from production_cache import ROOT
from pbai_video import hyperframes_cmd


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    workspace, output = args.workspace.resolve(), args.output.resolve()
    if not (workspace / "package.json").is_file() or not (workspace / "index.html").is_file():
        raise ValueError("Explicit workspace index.html and package.json required")
    profile_file = ROOT / "render-profile.json"
    profile = json.loads(profile_file.read_text()) if profile_file.exists() else {}
    workers = profile.get("workers", 1) if profile.get("cpu_count") == os.cpu_count() else 1
    output.parent.mkdir(parents=True, exist_ok=True)
    start = time.perf_counter()
    hf = hyperframes_cmd()
    for step in ("lint", "validate", "inspect"):
        if step in profile.get("skip_checks", []):
            continue
        subprocess.run(hf + [step], cwd=workspace, check=True, timeout=180)
    checked = time.perf_counter()
    subprocess.run(hf + ["render", ".", "--workers", str(workers), "--quality", "looks", "--fps", "30",
                    "--no-browser-gpu", "--sdr", "-o", str(output)], cwd=workspace, check=True, timeout=1800)
    result = {"check_seconds": checked - start, "render_seconds": time.perf_counter() - checked,
              "workers": workers, "quality": "looks", "fps": 30, "output_bytes": output.stat().st_size}
    (output.parent / "render-timing.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result))


if __name__ == "__main__":
    from winlock import ensure_utf8_mode
    ensure_utf8_mode()
    main()
