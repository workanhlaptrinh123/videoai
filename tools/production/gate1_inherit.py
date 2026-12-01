"""Gate 1 content-only inheritance: reuse a real owner receipt when narration/title/caption are unchanged."""
from __future__ import annotations

import json
import re
from pathlib import Path

from aid_workflow import content_diff, content_sha256
from workflow import ROOT, file_hash

FACTORY = ROOT / "video-factory"
COORD_OUTBOX = ROOT / "openclaw" / "workspaces" / "aid-coordinator" / "outbox"
PARENT_KEYS = ("parent_job", "parent_job_id", "redo_of", "source_job", "previous_job_id")


def _version_number(version):
    match = re.fullmatch(r"v([0-9]{1,3})", str(version or ""))
    return int(match.group(1)) if match else None


def _read_json(path):
    path = Path(path)
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8-sig"))


def related_job_ids(script):
    job = str(script.get("job_id") or "").strip()
    jobs = [job] if job else []
    for key in PARENT_KEYS:
        value = str(script.get(key) or "").strip()
        if value and value not in jobs:
            jobs.append(value)
    return jobs


def _script_candidates(job, version):
    current = _version_number(version)
    found = []
    for path in [
        *sorted((FACTORY / "output").glob(f"{job}-v*/approved-script.json")),
        *sorted(COORD_OUTBOX.glob(f"{job}-v*-script.json")),
        *sorted(COORD_OUTBOX.glob(f"{job}-v*-approved-script.json")),
    ]:
        script = _read_json(path)
        if not script or script.get("job_id") != job:
            continue
        ver = str(script.get("version") or "")
        number = _version_number(ver)
        if number is None:
            continue
        if current is not None and number >= current and path.resolve() != Path(path).resolve():
            # include same-or-lower only; current file may also be in output/
            if number > current:
                continue
            if number == current:
                continue
        if current is not None and number >= current:
            continue
        found.append((number, ver, path, script))
    # unique by version, prefer output approved-script
    best = {}
    for item in found:
        number, ver, path, script = item
        previous = best.get(number)
        prefer_output = "approved-script.json" in path.name and "output" in path.parts
        if previous is None or (prefer_output and "output" not in previous[2].parts):
            best[number] = item
    return [best[n] for n in sorted(best, reverse=True)]


def _approval_for_version(job, version, script_path):
    outbox = COORD_OUTBOX / f"{job}-{version}-approval.json"
    data = _read_json(outbox)
    if data:
        return data, outbox
    handoff = FACTORY / "output" / f"{job}-{version}" / "handoff.json"
    payload = _read_json(handoff) or {}
    ref = payload.get("approval_ref") or payload.get("approval")
    if ref:
        return ref, handoff
    return None, None


def is_real_owner_receipt(approval, script_path, owners, receipt_lookup):
    if not isinstance(approval, dict):
        return False
    if str(approval.get("owner_id")) not in owners:
        return False
    if approval.get("gate") != 1 or str(approval.get("channel") or "") != "telegram":
        return False
    if not str(approval.get("message_id", "")).strip() or not str(approval.get("text", "")).strip():
        return False
    if script_path and approval.get("script_sha256"):
        try:
            if approval.get("inherited_from"):
                original = (approval.get("inherited_from") or {}).get("script_sha256")
                if original and original != file_hash(script_path) and approval["script_sha256"] not in {file_hash(script_path), original}:
                    # Prior inherited receipts: original hash must match this prior script
                    if original != file_hash(script_path):
                        return False
            elif approval["script_sha256"] != file_hash(script_path):
                return False
        except OSError:
            return False
    try:
        trusted = receipt_lookup(script_path, approval["owner_id"], approval["message_id"])
    except (ValueError, OSError, KeyError):
        return False
    return trusted.get("text") == approval.get("text")


def find_inheritable_receipt(script, script_path, current_hash, owners, receipt_lookup):
    """Return inherited receipt + meta, or None if content changed / no real prior receipt."""
    digest = content_sha256(script)
    job, version = script.get("job_id"), script.get("version")
    diffs = None
    considered = []
    for job_id in related_job_ids(script):
        for number, ver, prior_path, prior_script in _script_candidates(job_id, version if job_id == job else "v999"):
            considered.append(f"{job_id}-{ver}")
            prior_diff = content_diff(script, prior_script)
            if prior_diff:
                if diffs is None:
                    diffs = {"version": ver, "job_id": job_id, "fields": prior_diff}
                continue
            approval, approval_path = _approval_for_version(job_id, ver, prior_path)
            if not is_real_owner_receipt(approval, prior_path, owners, receipt_lookup):
                continue
            prior_hash = file_hash(prior_path)
            inherited = {
                "gate": 1,
                "channel": "telegram",
                "owner_id": str(approval["owner_id"]),
                "message_id": str(approval["message_id"]),
                "text": approval["text"],
                "timestamp": approval.get("timestamp"),
                "script_sha256": current_hash,
                "content_sha256": digest,
                "inherited_from": {
                    "job_id": job_id,
                    "version": ver,
                    "script_path": str(prior_path),
                    "script_sha256": prior_hash,
                    "approval_path": str(approval_path) if approval_path else None,
                    "owner_id": str(approval["owner_id"]),
                    "message_id": str(approval["message_id"]),
                },
                "binding": (
                    "Inherited Gate 1: title, caption/hashtags and narration are unchanged from a prior "
                    "owner-approved version. The owner Telegram message was not fabricated."
                ),
            }
            return {
                "ok": True,
                "inherited": True,
                "approval": inherited,
                "content_sha256": digest,
                "source": inherited["inherited_from"],
                "considered": considered,
            }
    return {
        "ok": False,
        "inherited": False,
        "content_sha256": digest,
        "diff": diffs,
        "considered": considered,
        "script_path": str(script_path),
        "job_id": job,
        "version": version,
    }


def exact_receipt_valid(approval, script_hash, script_path, owners, receipt_lookup):
    if not isinstance(approval, dict):
        return False
    if str(approval.get("owner_id")) not in owners or approval.get("gate") != 1:
        return False
    if not str(approval.get("message_id", "")).strip() or not str(approval.get("text", "")).strip():
        return False
    if approval.get("script_sha256") != script_hash:
        return False
    if approval.get("inherited_from"):
        # Inherited receipts are validated separately; exact path is for a fresh owner approval of this file.
        return False
    try:
        trusted = receipt_lookup(script_path, approval["owner_id"], approval["message_id"])
    except (ValueError, OSError, KeyError):
        return False
    return approval.get("channel") == "telegram" and trusted.get("text") == approval.get("text")