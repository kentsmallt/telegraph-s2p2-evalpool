#!/usr/bin/env python3
"""Comprehensive offline unit tests for Telegraph Season II Part 2 Eval Pool Material."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "validator"))
sys.path.insert(0, str(ROOT / "scripts"))

import validate_evalpool as ve  # noqa: E402
import sign_and_upload as su  # noqa: E402


class TestAllDatasets(unittest.TestCase):
    def test_all_jsonl_batches_pass_node_rules(self) -> None:
        data_dir = ROOT / "data"
        files = sorted(data_dir.glob("*.jsonl"))
        self.assertEqual(len(files), 5, "Expected 5 intent JSONL files")
        total = 0
        for fp in files:
            res = ve.validate_jsonl_file(fp, fp.stem)
            self.assertEqual(res["errors"], [], f"Errors in {fp.name}: {res['errors']}")
            self.assertLess(res["max_prompt_similarity"], ve.NEAR_DUP_THRESHOLD)
            total += res["rows"]
        self.assertEqual(total, 62, "Expected 62 total validated rows (2 truth_source + 60 preference_pair)")

    def test_truth_source_files_match_yaml(self) -> None:
        for intent_id in ("STOCK_PRICE_ASX_EQUITY", "STOCK_PRICE_US_EQUITY"):
            fp = ROOT / "data" / f"{intent_id}.jsonl"
            lines = [ln for ln in fp.read_text(encoding="utf-8").splitlines() if ln.strip()]
            self.assertEqual(len(lines), 1)
            row = json.loads(lines[0])
            self.assertEqual(row["label_kind"], "truth_source")
            self.assertEqual(row["intent_id"], intent_id)
            errs = ve.validate_truth_source(row, intent_id)
            self.assertEqual(errs, [])


class TestValidatorNegativeCases(unittest.TestCase):
    def test_rejects_missing_truth(self) -> None:
        line = json.dumps({
            "prompt": "A valid prompt that is longer than sixteen characters.",
            "chosen": "A valid better answer here.",
            "rejected": "A worse answer here.",
            "label_kind": "preference_pair",
        })
        errs, _ = ve.validate_row(line, "CODE_GENERATION_GENERAL")
        self.assertTrue(any("missing_field: truth" in e for e in errs))

    def test_rejects_identical_chosen_and_rejected(self) -> None:
        line = json.dumps({
            "prompt": "A valid prompt that is longer than sixteen characters.",
            "truth": "Distinct expert reference answer.",
            "chosen": "Same exact answer text.",
            "rejected": "Same   exact   answer text.",
            "label_kind": "preference_pair",
        })
        errs, _ = ve.validate_row(line, "CODE_GENERATION_GENERAL")
        self.assertTrue(any("identical_answers" in e for e in errs))

    def test_rejects_private_ip_truth_source(self) -> None:
        bad_yaml = "version: '1'\nkind: miner\nslug: bad\nbase_url: https://127.0.0.1\nauth: {type: none}\nendpoints: [{path: /x, method: GET, intents: [STOCK_PRICE_ASX_EQUITY]}]\n"
        line = json.dumps({"label_kind": "truth_source", "source": bad_yaml})
        errs, _ = ve.validate_row(line, "STOCK_PRICE_ASX_EQUITY")
        self.assertTrue(any("source_url_rejected" in e for e in errs))

    def test_rejects_auth_key_in_truth_source(self) -> None:
        bad_yaml = "version: '1'\nkind: miner\nslug: bad\nbase_url: https://api.example.com\nauth: {type: bearer, env_var: KEY}\nendpoints: [{path: /x, method: GET, intents: [STOCK_PRICE_ASX_EQUITY]}]\n"
        line = json.dumps({"label_kind": "truth_source", "source": bad_yaml})
        errs, _ = ve.validate_row(line, "STOCK_PRICE_ASX_EQUITY")
        self.assertTrue(any("source_auth_unsupported" in e for e in errs))

    def test_rejects_control_chars(self) -> None:
        line = json.dumps({
            "prompt": "Prompt with control char \u0007 inside it.",
            "truth": "Valid expert truth text.",
            "chosen": "Valid chosen text.",
            "rejected": "Valid rejected text.",
        })
        errs, _ = ve.validate_row(line, "PACKAGE_STATUS_GENERAL")
        self.assertTrue(any("control_chars" in e for e in errs))


class TestSigningMessage(unittest.TestCase):
    def test_exact_five_line_eip191_format(self) -> None:
        body = b'{"a":1}\n'
        msg, sha = su.build_signing_message("STOCK_PRICE_ASX_EQUITY", body, "deadbeef12345678", 11155111)
        lines = msg.split("\n")
        self.assertEqual(len(lines), 5)
        self.assertEqual(lines[0], "Telegraph eval-pool submission v1")
        self.assertEqual(lines[1], "intent_id: STOCK_PRICE_ASX_EQUITY")
        self.assertEqual(lines[2], f"body_sha256: {sha}")
        self.assertEqual(lines[3], "nonce: deadbeef12345678")
        self.assertEqual(lines[4], "chain_id: 11155111")
        self.assertFalse(msg.endswith("\n"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
