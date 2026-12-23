#!/usr/bin/env python3
"""Strict offline validator for Telegraph Evaluation Pool Material (Season II Part 2).

Implements the exact validation rules documented at:
https://anjoman.ai/docs/scoring/contribute-evaluation-data
"""
from __future__ import annotations

import ipaddress
import json
import sys
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

MAX_ROW_BYTES = 64 * 1024
MAX_SOURCE_BYTES = 32 * 1024
MAX_SOURCE_ENDPOINTS = 32
PROMPT_MIN, PROMPT_MAX = 16, 16_000
ANSWER_MIN, ANSWER_MAX = 8, 32_000
NEAR_DUP_THRESHOLD = 0.85
VALID_LABEL_KINDS = {"preference_pair", "ground_truth", "graded_exemplar", "truth_source"}
SYNTHETIC_KINDS = {"llm", "synthetic", "generated", "model"}


def normalize_text(s: str) -> str:
    nfc = unicodedata.normalize("NFC", s)
    return " ".join(nfc.split())


def has_disallowed_control_chars(s: str) -> bool:
    for ch in s:
        if ch == "\x00":
            return True
        code = ord(ch)
        if code < 32 and ch not in ("\n", "\r", "\t"):
            return True
    return False


def is_public_https_url(url: str) -> tuple[bool, str]:
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.netloc:
        return False, "source_url_rejected: must be absolute https:// URL"
    if parsed.username or parsed.password:
        return False, "source_url_rejected: credentials in URL forbidden"
    host = (parsed.hostname or "").lower()
    if host in {"localhost", "127.0.0.1", "::1"} or host.endswith((".local", ".internal")):
        return False, f"source_url_rejected: forbidden host {host}"
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False, f"source_url_rejected: non-public IP {host}"
    except ValueError:
        pass
    return True, ""


def validate_truth_source(row: dict[str, Any], expected_intent: str) -> list[str]:
    errs: list[str] = []
    for forbidden in ("prompt", "truth", "chosen", "rejected"):
        if forbidden in row and row[forbidden] not in (None, ""):
            errs.append(f"rejected: truth_source row must not contain {forbidden}")
    source = row.get("source")
    if source is None:
        return errs + ["source_unparseable: missing source field"]
    if isinstance(source, str):
        if len(source.encode("utf-8")) > MAX_SOURCE_BYTES:
            errs.append("source_too_large: exceeds 32 KiB")
        if yaml is None:
            errs.append("source_unparseable: PyYAML not installed")
            return errs
        try:
            doc = yaml.safe_load(source)
        except Exception as exc:
            return errs + [f"source_unparseable: {exc}"]
    elif isinstance(source, dict):
        if len(json.dumps(source).encode("utf-8")) > MAX_SOURCE_BYTES:
            errs.append("source_too_large: exceeds 32 KiB")
        doc = source
    else:
        return errs + ["source_unparseable: source must be YAML string or JSON object"]

    if not isinstance(doc, dict):
        return errs + ["source_unparseable: YAML root must be mapping"]
    if doc.get("kind") != "miner" or not doc.get("slug"):
        errs.append("source_unparseable: requires kind: miner and non-empty slug")

    auth = doc.get("auth") or {}
    if not isinstance(auth, dict) or auth.get("type") != "none" or auth.get("inject") or auth.get("env_var"):
        errs.append("source_auth_unsupported: auth.type must be 'none' with no inject/env_var")

    base_url = doc.get("base_url", "")
    ok, msg = is_public_https_url(base_url)
    if not ok:
        errs.append(msg)

    endpoints = doc.get("endpoints")
    if not isinstance(endpoints, list) or not endpoints:
        errs.append("source_no_endpoint: endpoints list is empty")
        return errs
    if len(endpoints) > MAX_SOURCE_ENDPOINTS:
        errs.append("source_too_large: more than 32 endpoints")

    matched_intent = False
    for ep in endpoints:
        if not isinstance(ep, dict):
            errs.append("source_unparseable: endpoint must be mapping")
            continue
        ext_path = ep.get("external_path", "")
        if isinstance(ext_path, str) and (ext_path.startswith("http://") or ext_path.startswith("https://")):
            errs.append("source_url_rejected: external_path must be a path, not a URL")
        ep_base = ep.get("endpoint_base_url")
        if ep_base:
            ok2, msg2 = is_public_https_url(ep_base)
            if not ok2:
                errs.append(msg2)
        ep_intents = ep.get("intents") or []
        if expected_intent in ep_intents or "*" in ep_intents:
            matched_intent = True
    if not matched_intent:
        errs.append(f"source_no_endpoint: no endpoint lists {expected_intent} or '*'")
    return errs


def validate_row(raw_line: str, expected_intent: str) -> tuple[list[str], dict[str, Any] | None]:
    errs: list[str] = []
    raw_bytes = raw_line.encode("utf-8")
    if len(raw_bytes) > MAX_ROW_BYTES:
        return [f"too_long: row exceeds {MAX_ROW_BYTES} bytes"], None
    if "\x00" in raw_line:
        return ["control_chars: NUL byte in row"], None
    try:
        row = json.loads(raw_line)
    except json.JSONDecodeError as exc:
        return [f"malformed_payload: {exc}"], None
    if not isinstance(row, dict):
        return ["malformed_payload: row must be a JSON object"], None

    if "intent_id" in row and row["intent_id"] != expected_intent:
        errs.append(f"intent_mismatch: got {row['intent_id']}, expected {expected_intent}")

    label_kind = row.get("label_kind", "preference_pair")
    if label_kind not in VALID_LABEL_KINDS:
        return errs + [f"unknown_label_kind: {label_kind}"], row

    if label_kind == "truth_source":
        errs.extend(validate_truth_source(row, expected_intent))
        return errs, row

    if "source" in row:
        errs.append("malformed_payload: non-truth_source row must not have source field")

    prompt = row.get("prompt", "")
    truth = row.get("truth", "")
    chosen = row.get("chosen", "")
    rejected = row.get("rejected", "")

    for fname, fval in (("prompt", prompt), ("truth", truth), ("chosen", chosen), ("rejected", rejected)):
        if fval and (not isinstance(fval, str) or has_disallowed_control_chars(fval)):
            errs.append(f"control_chars: invalid string in {fname}")

    if not isinstance(prompt, str) or not normalize_text(prompt):
        errs.append("missing_field: prompt is required")
    else:
        plen = len(normalize_text(prompt))
        if plen < PROMPT_MIN or plen > PROMPT_MAX:
            errs.append(f"too_short/too_long: prompt length {plen} outside [{PROMPT_MIN}, {PROMPT_MAX}]")

    if label_kind == "preference_pair":
        for req in ("truth", "chosen", "rejected"):
            val = row.get(req, "")
            if not isinstance(val, str) or not normalize_text(val):
                errs.append(f"missing_field: {req} is required for preference_pair")
            else:
                vlen = len(normalize_text(val))
                if vlen < ANSWER_MIN or vlen > ANSWER_MAX:
                    errs.append(f"too_short/too_long: {req} length {vlen} outside [{ANSWER_MIN}, {ANSWER_MAX}]")
        if normalize_text(str(chosen)) == normalize_text(str(rejected)):
            errs.append("identical_answers: chosen equals rejected")
        if normalize_text(str(truth)) == normalize_text(str(rejected)):
            errs.append("identical_answers: truth equals rejected")
    else:
        if not isinstance(chosen, str) or not normalize_text(chosen):
            errs.append("missing_field: chosen is required")
        elif rejected and normalize_text(chosen) == normalize_text(str(rejected)):
            errs.append("identical_answers: chosen equals rejected")

    prov = row.get("provenance")
    if isinstance(prov, dict):
        sk = str(prov.get("source_kind", "")).lower()
        if sk in SYNTHETIC_KINDS:
            errs.append(f"unverified_provenance: synthetic source_kind '{sk}'")
        surl = prov.get("source_url", "")
        if surl and not (str(surl).startswith("https://") or str(surl).startswith("http://")):
            errs.append("invalid_provenance: source_url must be http(s)")

    return errs, row


def validate_jsonl_file(path: Path, expected_intent: str) -> dict[str, Any]:
    lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    errors: list[str] = []
    prompts: list[str] = []
    for idx, line in enumerate(lines, start=1):
        row_errs, row = validate_row(line, expected_intent)
        for e in row_errs:
            errors.append(f"{path.name}:row {idx}: {e}")
        if row and row.get("label_kind", "preference_pair") != "truth_source" and isinstance(row.get("prompt"), str):
            prompts.append(normalize_text(row["prompt"]))

    # Pairwise exact & near-duplicate check (< 85% threshold)
    max_sim = 0.0
    for i in range(len(prompts)):
        for j in range(i + 1, len(prompts)):
            if prompts[i] == prompts[j]:
                errors.append(f"{path.name}: duplicate_case between rows {i+1} and {j+1}")
                max_sim = 1.0
            else:
                sim = SequenceMatcher(None, prompts[i], prompts[j]).ratio()
                if sim > max_sim:
                    max_sim = sim
                if sim >= NEAR_DUP_THRESHOLD:
                    errors.append(f"{path.name}: near_duplicate ({sim:.3f}) between rows {i+1} and {j+1}")

    return {
        "file": path.name,
        "intent_id": expected_intent,
        "rows": len(lines),
        "max_prompt_similarity": round(max_sim, 4),
        "errors": errors,
    }


def main(argv: list[str]) -> int:
    data_dir = Path(argv[1]) if len(argv) > 1 else Path(__file__).resolve().parent.parent / "data"
    files = sorted(data_dir.glob("*.jsonl"))
    if not files:
        print(f"No JSONL files found in {data_dir}", file=sys.stderr)
        return 1
    total_rows = 0
    total_errors = 0
    for fp in files:
        intent_id = fp.stem
        res = validate_jsonl_file(fp, intent_id)
        total_rows += res["rows"]
        total_errors += len(res["errors"])
        status = "PASS" if not res["errors"] else "FAIL"
        print(f"[{status}] {res['file']} | intent={intent_id} | rows={res['rows']} | max_sim={res['max_prompt_similarity']}")
        for e in res["errors"]:
            print(f"   ERROR: {e}")
    print(f"\nTOTAL: {len(files)} files, {total_rows} rows, {total_errors} errors")
    return 0 if total_errors == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
