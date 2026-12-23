# Telegraph Season II Part 2 — Evaluation Pool Material

Verified, zero-duplicate Evaluation Pool Material (`truth_source` + `preference_pair`) and offline node-spec validation suite for **Telegraph Hackathon — Season II Part 2** (17 Dec 2026 – 1 Jan 2027, 23:59 UTC).

## Included Contributions (62 Validated Rows across 5 Canonical Intents)

| File | Canonical Intent | Class | Mission | Rows | Max Pairwise Similarity |
|---|---|---|---|---:|---:|
| `data/STOCK_PRICE_ASX_EQUITY.jsonl` | `STOCK_PRICE_ASX_EQUITY` | `deterministic` | Mission 03 (Institutional Markets) | 1 (`truth_source`) | 0.0000 |
| `data/STOCK_PRICE_US_EQUITY.jsonl` | `STOCK_PRICE_US_EQUITY` | `deterministic` | Mission 03 (Institutional Markets) | 1 (`truth_source`) | 0.0000 |
| `data/PACKAGE_STATUS_GENERAL.jsonl` | `PACKAGE_STATUS_GENERAL` | `judgment` | Mission 16 (Business & Commerce #266) | 20 (`preference_pair`) | 0.2523 |
| `data/PRODUCT_AUTHENTICITY_GENERAL.jsonl` | `PRODUCT_AUTHENTICITY_GENERAL` | `judgment` | Mission 16 (Business & Commerce #266) | 20 (`preference_pair`) | 0.1493 |
| `data/CODE_GENERATION_GENERAL.jsonl` | `CODE_GENERATION_GENERAL` | `judgment` | Mission 18 (Science & Engineering #268) | 20 (`preference_pair`) | 0.4464 |

### Live Truth-Source Verification (2026-12-23)
- **`STOCK_PRICE_ASX_EQUITY`** (`truth-asx-markitdigital`, `https://asx.api.markitdigital.com/asx-research/1.0/companies/{symbol}/header`, `auth.type: none`):
  - All 5 canonical `question_keys` returned HTTP 200 OK: `BHP` (AUD 57.81), `CBA` (AUD 160.47), `CSL` (AUD 199.09), `NAB` (AUD 35.50), `WBC` (AUD 33.72).
  - Addresses a live bootstrapping gap on `devnode.telegraphprotocol.com` (`eligible=3`, `eligible_submitters=2/2`, below `min_submitters=3`).
- **`STOCK_PRICE_US_EQUITY`** (`truth-yahoo-finance-us-chart`, `https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval=1d&range=1d`, `auth.type: none`):
  - All 5 canonical `question_keys` returned HTTP 200 OK: `AAPL` (USD 341.54), `MSFT` (USD 458.91), `GOOGL` (USD 289.92), `AMZN` (USD 272.83), `NVDA` (USD 134.93).

## Reproduce Validation & Tests Locally

```bash
python3 validator/validate_evalpool.py
python3 -m unittest discover -s tests -v
python3 scripts/sign_and_upload.py --file data/STOCK_PRICE_ASX_EQUITY.jsonl --intent STOCK_PRICE_ASX_EQUITY --dry-run
```

All 62 rows pass the Telegraph node validation rules (UTF-8, no control chars, row <= 64 KiB, prompt 16..16,000 chars, truth/chosen/rejected 8..32,000 chars, `chosen != rejected`, `truth != rejected`, pairwise similarity < 0.85, attested `https://` provenance, and strict `truth_source` YAML/HTTPS/no-auth checks) with **0 errors** and **8/8 unit tests passing**.
