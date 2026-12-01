"""Tests for Gate 1 content-only hash and inheritance (no live submit)."""
import copy
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from aid_workflow import content_diff, content_fields, content_sha256
from gate1_inherit import find_inheritable_receipt, is_real_owner_receipt

V2 = Path(os.environ.get("PBAI_TEST_V2", "fixtures/v2-script.json"))
V3 = Path(os.environ.get("PBAI_TEST_V3", "fixtures/v3-script.json"))
OWNERS = {"100000001", "100000002", "100000003"}


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


class ContentHashTests(unittest.TestCase):
    def test_v2_v3_content_matches(self):
        v2, v3 = load(V2), load(V3)
        self.assertEqual(content_fields(v2), content_fields(v3))
        self.assertEqual(content_sha256(v2), content_sha256(v3))
        self.assertFalse(content_diff(v3, v2))

    def test_image_fields_ignored(self):
        v3 = load(V3)
        other = copy.deepcopy(v3)
        other["scenes"][0]["image"] = "C:\\PhongBanAI\\state\\other.png"
        other["scenes"][0]["image_source"] = "elsewhere"
        other["scenes"][0]["images"] = []
        other["rate"] = "+5%"
        other["version"] = "v9"
        self.assertEqual(content_sha256(v3), content_sha256(other))

    def test_title_change_is_content(self):
        v3 = load(V3)
        other = copy.deepcopy(v3)
        other["title"] = "Changed title"
        self.assertNotEqual(content_sha256(v3), content_sha256(other))
        self.assertIn("title", content_diff(other, v3))

    def test_narration_change_is_content(self):
        v3 = load(V3)
        other = copy.deepcopy(v3)
        other["scenes"][0]["voice"] = "Loi doc khac."
        self.assertIn("narration", content_diff(other, v3))


class InheritLogicTests(unittest.TestCase):
    def test_inherit_v3_from_v2_when_receipt_trusted(self):
        v3 = load(V3)
        current_hash = "abc123"

        def lookup(script_path, owner, message_id):
            self.assertEqual(str(owner), "100000001")
            self.assertEqual(str(message_id), "750")
            return {"text": "ok e tạo video đi em, giọng nhanh 1 chút, a thấy hơi chậm giọng đọc"}

        result = find_inheritable_receipt(v3, V3, current_hash, OWNERS, lookup)
        self.assertTrue(result["ok"], result)
        self.assertTrue(result["inherited"])
        approval = result["approval"]
        self.assertEqual(approval["owner_id"], "100000001")
        self.assertEqual(approval["message_id"], "750")
        self.assertEqual(approval["script_sha256"], current_hash)
        self.assertEqual(approval["inherited_from"]["version"], "v2")
        self.assertEqual(approval["content_sha256"], content_sha256(v3))
        self.assertNotIn("fake", approval["binding"].lower())

    def test_content_change_blocks_inherit(self):
        v3 = load(V3)
        v3["caption"] = "Caption moi hoan toan."

        def lookup(*args, **kwargs):
            return {"text": "ok e tạo video đi em, giọng nhanh 1 chút, a thấy hơi chậm giọng đọc"}

        result = find_inheritable_receipt(v3, V3, "hash", OWNERS, lookup)
        self.assertFalse(result["ok"])
        self.assertIn("caption", (result.get("diff") or {}).get("fields") or {})

    def test_untrusted_receipt_rejected(self):
        approval = {
            "gate": 1,
            "channel": "telegram",
            "owner_id": "1",
            "message_id": "1",
            "text": "ok",
            "script_sha256": "x",
        }
        self.assertFalse(is_real_owner_receipt(approval, V2, OWNERS, lambda *a, **k: {"text": "ok"}))


if __name__ == "__main__":
    unittest.main(verbosity=2)
