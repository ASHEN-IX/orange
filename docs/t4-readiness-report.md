# CX PULSE — T4 readiness report

Date: 2026-12-13. Scope: platform readiness to receive the teammate's T1/T2/T3 models. **No real
model, real data, real-model evaluation, or AWS deployment exists yet; none is claimed.**

## Decisions (three separate)

| Decision | Verdict | Basis |
| --- | --- | --- |
| 1. Synthetic demonstration | **GO** | Gates 1–9, 12 executed and passed (below). Data and models are synthetic and labelled so. |
| 2. Receiving real model artifacts (T1/T2) | **GO (platform side)** | Manifest validation, checksum, real Triton inference, parity CLI, independent per-task activation and no-fallback behaviour were executed with the **test model only**. Not proven with a real T1/T2 artifact; first real delivery must pass the steps in `docs/model-integration.md`. |
| 3. AWS deployment | **NO-GO (not yet)** | The production stack was run and verified **locally** (Docker Compose, port 8088). It has not been run on EC2, no IAM role/Bedrock model ID exists, no domain/TLS certificate exists, and no HTTPS test was run. |

## Gate evidence (executed in this session unless stated)

| # | Gate | Result |
| --- | --- | --- |
| 1 | Backend tests | 54 passed; ruff check/format clean |
| 2 | Frontend lint, typecheck, build | passed |
| 3 | Manifest validation (schema, pickle rejection, checksum) | passed (`validate` CLI + tests) |
| 4 | Real Triton start, explicit load, ready | passed — `nvcr.io/nvidia/tritonserver:26.09-py3`, CPU, test model READY |
| 5 | Real inference through backend → Triton | `[1,2,3,4]` → 30.5 (expected), `source: real_model`, `is_test_model: true` |
| 6 | Invalid input rejected | HTTP 422 |
| 7 | Triton down → explicit unavailable, no fallback | `model_unavailable`; T1/T2 stay synthetic/ready; no silent substitution |
| 8 | Parity CLI | `PARITY PASSED` (2 cases); T1 without manifest correctly refused |
| 9 | UI in built-in browser | /qoe, /complaints classify, /churn panel, Copilot propose→confirm verified. `/models` readiness panel and Actions status-move buttons **not individually exercised** |
| 10 | Production stack locally | nginx 401 without auth / 200 with; only nginx publishes a port; Triton ports unpublished, metrics reachable internally; backend/frontend uid 10001; 400 KB body → 413 |
| 11 | Actions persistence | action survived backend restart (volume); online backup produced integrity-ok SQLite |
| 12 | Secrets scan of tracked/untracked files | none found (test htpasswd/token kept in scratchpad, not committed) |
| 13 | Rollback script | **not executed** (syntax-checked only) |
| 14 | Restore script | **not executed** (syntax-checked only) |
| 15 | Bedrock live call | **not executed** — no model ID/credentials; deterministic and `deterministic_fallback` paths covered by tests |
| 16 | HTTPS | **not executed** — template prepared only |
| 17 | GPU Triton | **not executed** — no GPU on this host; override file provided |

## Known gaps / blockers

* **Bedrock model ID**: not invented. Supply `BEDROCK_MODEL_ID`/`BEDROCK_REGION` and an IAM role.
* **Domain & certificate** for HTTPS: external.
* **Real T1/T2 artifacts, feature exports and labels**: from the teammate. Evaluation (AP, weighted
  F1, T3 correlation vs November churn) cannot be reported until then; metrics are shown only from
  the manifest and labelled as supplied.
* QoE formula is provisional until validated against the November label.
* Not done: contract_version bump / `missing_components` field on the CX schema; documenting Phase 3
  in `docs/data-contracts.md`; invalidating the persistent-actions query after a Copilot confirm.
* Triton image is ~25 GB; first pull on EC2 needs disk and time. Digest is pinned.
