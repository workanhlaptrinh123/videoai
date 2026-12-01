#!/usr/bin/env python3
"""Create a clean, source-only MC Video runtime archive."""

from __future__ import annotations

import argparse
import json
import subprocess
import zipfile
from pathlib import Path


EXCLUDED_PARTS = {".git", ".github", ".venv", "venv", "node_modules", "models", "jobs", "working", "media"}
EXCLUDED_NAMES = {".env", ".env.local"}
EXCLUDED_SUFFIXES = {".mp4", ".mov", ".mkv", ".webm", ".wav", ".mp3", ".zip", ".7z", ".bak"}


def tracked_files(root: Path) -> list[Path]:
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-z"],
            check=True,
            capture_output=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return [p.relative_to(root) for p in root.rglob("*") if p.is_file()]
    return [Path(item) for item in result.stdout.decode("utf-8").split("\0") if item]


def included(path: Path) -> bool:
    if any(part in EXCLUDED_PARTS for part in path.parts):
        return False
    if path.name in EXCLUDED_NAMES or path.name.endswith(".bak-"):
        return False
    return path.suffix.lower() not in EXCLUDED_SUFFIXES


def source_commit(root: Path) -> str:
    try:
        return subprocess.check_output(
            ["git", "-C", str(root), "rev-parse", "HEAD"], text=True
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--version", required=True)
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    files = [path for path in tracked_files(root) if included(path)]
    if not files:
        raise SystemExit("No source files found")

    manifest = {
        "schema_version": 1,
        "product": "mc-video",
        "version": args.version,
        "source_commit": source_commit(root),
        "source_repo": "https://github.com/workanhlaptrinh123/videoai",
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("mc-video/MC-VIDEO-MANIFEST.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
        for relative in files:
            archive.write(root / relative, Path("mc-video") / relative)
    print(f"created={args.output} files={len(files)} commit={manifest['source_commit']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
