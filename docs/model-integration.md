# Model integration guide (T1 / T2 / T3)

How a trained model is delivered to CX PULSE, validated and activated **without architectural
changes**. Each task is activated independently; the others keep their current provider.

| Task | Id | Provider choices | Output the platform expects |
| --- | --- | --- | --- |
| T1 churn (AP) | `churn_prediction` | `synthetic`, `triton`, `unavailable` | one score per row; `prediction_horizon_days` required; `calibration` declared |
| T2 CRM contact typology (weighted F1, no text) | `contact_typology` | same | class probabilities/logits/class index + `class_mapping` |
| T3 QoE 0–100 | `qoe_scoring` | `synthetic`, `formula`, `unavailable` | computed by the FastAPI formula engine (versioned formula), not a model provider |

> Until artifacts are received **and** pass every step below, T1/T2 stay `synthetic` or
> `unavailable`. The UI labels provenance per task (`synthetic` / `real_model` / `unavailable`);
> mixing is allowed and never hides which task is synthetic. The bundled `cxp_integration_test`
> model is a labelled deterministic test (`is_test_model: true`); it never counts as T1/T2/T3.

## Delivery steps (per task)

1. **Import** – place the artifact under `model_repository/<triton_model_name>/<version>/` with a
   Triton `config.pbtxt`, and the manifest at `model_repository/manifests/<name>.manifest.json`.
   ONNX is the first-class format. Allowed formats: `onnx`, `xgboost_json`, `lightgbm_text`,
   `treelite`, `python_script` (needs `backend.reviewed_by`). **Pickle/joblib/dill/npy/npz are
   rejected** by the manifest validator (never loaded).
2. **Checksum + schema validation** – the manifest is strict (`extra=forbid`; JSON Schema in
   [model-manifest.schema.json](model-manifest.schema.json)). Run:
   `docker compose … exec backend python -m app.ml.cli validate manifests/<name>.manifest.json`
   – checks schema, path containment, SHA-256 and size. Training/validation periods must not overlap.
3. **Parity test** – add `test_cases` (inputs + expected outputs produced by the training stack) to
   the manifest, load the model in Triton (add its name to `TRITON_LOAD_MODELS`, restart the triton
   service) and run `python -m app.ml.cli parity <task_id>`. It must print `PARITY PASSED`. A manifest
   without test cases fails parity by design.
4. **Feature dataset** – publish `data/processed/features/<task_id>/features.parquet`
   (`entity_id`, the manifest `feature_names`, optional `governorate`/`product`) and
   `features.meta.json` with `data_version` equal to the manifest's. Mismatch → batch refuses.
5. **Activation** (this task only) – in `.env.production`: `<TASK>_PROVIDER=triton`,
   `<TASK>_MANIFEST=manifests/<name>.manifest.json` (relative to `model_repository/`),
   `TRITON_ENABLED=true`; then `scripts/deploy/deploy.sh`. Production start-up refuses
   `provider=triton` without Triton enabled and a manifest. There is **no silent fallback**: if Triton
   or the model is not ready the task reports `unavailable` and endpoints return 503/504/502.
6. **Batch** – `python -m app.ml.cli batch <task_id>` reads Parquet in bounded chunks (DuckDB),
   infers, and atomically publishes `predictions/<task>/runs/<run_id>/` + `LATEST`. Dashboards read
   only published runs; no population-wide inference happens in a dashboard request.
7. **App validation** – open `/models` (provenance, “Real model loaded”), `/churn` or `/complaints`
   (labels, score type), run one online request (`POST /api/v1/inference/churn/online`,
   `POST /api/v1/contacts/classify`), check Triton logs/metrics.
8. **Rollback** – set the task back to `synthetic`/`unavailable` (or restore the previous manifest)
   and redeploy; previous batch runs remain on disk, `LATEST` can be repointed to an earlier run id.
   Other tasks are unaffected.

## Interpretation rules

* A T1 score is called a **probability only when the manifest declares `calibration: calibrated`**;
  otherwise the UI says “risk score (uncalibrated)”.
* Model attribution (feature importance/SHAP) is shown only when the model genuinely provides it.
  Observed indicators (complaints, incidents, QoE) are always shown separately and never presented
  as model attribution.
* T2 class labels come from `class_mapping`; the synthetic placeholder labels are flagged in the UI.
* T3 follows `CX = 0.40·Behavior + 0.20·QoS + 0.40·QoE`; the QoE formula is versioned and
  provisional until validated against the November churn label (sign-flipped Pearson/Spearman).

## Manifest example

See `model_repository/manifests/cxp_integration_test.manifest.json` (test model only).
