"""Create a synthetic one-tree FIL fixture on the server, never a competition model.

Run in an isolated environment with numpy and xgboost-cpu==2.1.4.
Existing artifacts are refused. The original ONNX fixture is preserved.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import xgboost as xgb


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", type=Path, required=True)
    args = parser.parse_args()
    root = args.repository
    name = "cxp_fil_synthetic_test"
    target = root / name
    manifest_path = root / "manifests" / f"{name}.manifest.json"
    if target.exists() or manifest_path.exists():
        raise SystemExit("Refusing to overwrite an existing fixture.")
    values = np.array([[-2, 0, 0, 0], [-1, 0, 0, 0], [1, 0, 0, 0], [2, 0, 0, 0]], dtype=np.float32)
    model = xgb.train(
        {"objective": "reg:squarederror", "max_depth": 1, "eta": 1,
         "lambda": 0, "base_score": 0.5, "nthread": 1, "seed": 7,
         "tree_method": "hist"},
        xgb.DMatrix(values, label=[0, 0, 1, 1]), num_boost_round=1,
    )
    (target / "1").mkdir(parents=True)
    artifact = target / "1" / "model.json"
    model.save_model(artifact)
    expected = model.predict(xgb.DMatrix(values)).reshape(-1, 1).tolist()
    (target / "config.pbtxt").write_text('''name: "cxp_fil_synthetic_test"
backend: "fil"
max_batch_size: 64
input [{ name: "input__0" data_type: TYPE_FP32 dims: [4] }]
output [{ name: "output__0" data_type: TYPE_FP32 dims: [1] }]
instance_group [{ count: 1 kind: KIND_CPU }]
version_policy { specific { versions: [1] } }
parameters [{ key: "model_type" value: { string_value: "xgboost_json" } },
            { key: "output_class" value: { string_value: "false" } }]
''')
    data = artifact.read_bytes()
    manifest = {
        "manifest_schema_version": "1.0", "task_id": "integration_test", "is_test_model": True,
        "model": {"model_id": name, "version": "1"},
        "artifact": {"format": "xgboost_json", "path": f"{name}/1/model.json",
                     "sha256": hashlib.sha256(data).hexdigest(), "size_bytes": len(data)},
        "backend": {"type": "fil", "triton_model_name": name, "max_batch_size": 64},
        "inputs": [{"name": "input__0", "datatype": "FP32", "shape": [-1, 4]}],
        "outputs": [{"name": "output__0", "datatype": "FP32", "shape": [-1, 1], "semantics": "score"}],
        "feature_names": ["f0", "f1", "f2", "f3"], "preprocessing_version": "none",
        "calibration": "not_applicable", "data_version": "synthetic-fil-fixture-v1",
        "test_cases": [{"name": "native_xgboost_batch", "inputs": {"input__0": values.tolist()},
                        "expected_outputs": {"output__0": expected}, "rtol": 1e-5, "atol": 1e-6}],
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({"fixture": str(manifest_path), "synthetic": True, "native_outputs": expected}))


if __name__ == "__main__":
    main()
