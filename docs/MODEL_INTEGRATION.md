# Model integration

No trained T1/T2/T3 model artifact was found in the migrated project. Existing
synthetic application providers and the provisional QoE formula remain as-is.
No competition model has been trained or replaced by this deployment work.

`scripts/build_fil_test_model.py` creates a clearly labelled, one-tree
synthetic regression fixture `cxp_fil_synthetic_test` using isolated
`xgboost-cpu==2.1.4`. It refuses to overwrite existing artifacts and preserves
the original ONNX fixture. Native reference predictions on four samples are
`0, 0, 1, 1`. Triton prediction parity is still pending.

The generated repository contains:

```
cxp_fil_synthetic_test/config.pbtxt
cxp_fil_synthetic_test/1/model.json
manifests/cxp_fil_synthetic_test.manifest.json
```

FIL r25.08 requires `input__0` and `output__0`; the fixture uses FP32,
4 ordered features, batch size up to 64, one `KIND_CPU` instance and explicit
version 1. The FastAPI integration test now reads tensor names from the
manifest instead of assuming ONNX names.

For a real model, obtain the format, SHA-256, version, ordered feature names,
types, preprocessing version, missing-value policy, tensor shapes, output
semantics, class mapping and native reference test cases from the model owner.
Follow the existing manifest contract in `model-manifest.schema.json` and
`model-integration.md`. Never load pickle/joblib or unreviewed Python code.

FIL supports XGBoost JSON/binary, LightGBM text and Treelite checkpoints in
this release. Validate each artifact against the pinned Treelite version;
CatBoost and sklearn objects require a separately verified compatible export.
Do not assume a `.so` is the correct artifact format.

Stage each version in a new directory, validate checksums and metadata,
compare native and Triton predictions (FP32 tolerance rtol 1e-5, atol 1e-6
for the fixture, exact class agreement), then activate its manifest. Keep the
previous version available for rollback. Never activate the synthetic test
manifest as a churn, typology or QoE model.
