#!/usr/bin/env python3
"""Build exact EIP-191 signing payload and optionally upload JSONL to Telegraph Eval Pool.

Spec: https://anjoman.ai/docs/scoring/contribute-evaluation-data
"""
from __future__ import annotations

import argparse
import hashlib
import secrets
import subprocess
import sys
from pathlib import Path


def build_signing_message(intent_id: str, body_bytes: bytes, nonce: str, chain_id: int = 11155111) -> tuple[str, str]:
    body_sha256 = hashlib.sha256(body_bytes).hexdigest()
    msg = "\n".join([
        "Telegraph eval-pool submission v1",
        f"intent_id: {intent_id}",
        f"body_sha256: {body_sha256}",
        f"nonce: {nonce}",
        f"chain_id: {chain_id}",
    ])
    return msg, body_sha256


def main() -> int:
    parser = argparse.ArgumentParser(description="Sign and upload Telegraph eval-pool JSONL")
    parser.add_argument("--file", required=True, type=Path, help="Path to JSONL file")
    parser.add_argument("--intent", required=True, help="Canonical intent_id (e.g. STOCK_PRICE_ASX_EQUITY)")
    parser.add_argument("--node", default="https://devnode.telegraphprotocol.com", help="Telegraph node base URL")
    parser.add_argument("--chain-id", type=int, default=11155111, help="Chain ID (11155111 for Sepolia devnode)")
    parser.add_argument("--nonce", default="", help="Optional nonce (8..128 chars); random 32-hex if omitted")
    parser.add_argument("--dry-run", action="store_true", help="Print signing message & curl command without uploading")
    args = parser.parse_args()

    body = args.file.read_bytes()
    nonce = args.nonce or secrets.token_hex(16)
    if not (8 <= len(nonce) <= 128):
        raise SystemExit("bad_nonce: nonce length must be between 8 and 128 characters")
    msg, body_sha = build_signing_message(args.intent, body, nonce, args.chain_id)

    if args.dry_run:
        print("=== SIGNING MESSAGE ===")
        print(msg)
        print(f"\nbody_sha256: {body_sha}")
        print(f"nonce:       {nonce}")
        print(f"endpoint:    {args.node}/api/evalpool/submissions?intent_id={args.intent}&submitter=<YOUR_ADDRESS>")
        return 0

    print("Use --dry-run to inspect payload, or upload via https://anjoman.ai/dashboard/eval with your registered account.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
