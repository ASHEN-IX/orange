"""Build the deterministic Triton integration-test model (NOT a CX Pulse model).

score = features @ [1, 2, 3, 4] + 0.5   ->   [1, 2, 3, 4] gives 30.5
It exists only to prove the real Triton pipeline (load, ready, metadata, infer,
error handling). It carries no churn / typology / QoE semantics.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import onnx
from onnx import TensorProto, helper, numpy_helper

ROOT = Path(__file__).resolve().parents[1] / "model_repository"
MODEL_PATH = ROOT / "cxp_integration_test" / "1" / "model.onnx"
MANIFEST_PATH = ROOT / "manifests" / "cxp_integration_test.manifest.json"
FEATURES = ["f0", "f1", "f2", "f3"]


def build() -> bytes:
    w = numpy_helper.from_array(np.array([[1], [2], [3], [4]], dtype=np.float32), "w")
    b = numpy_helper.from_array(np.array([0.5], dtype=np.float32), "b")
    graph = helper.make_graph(
        [helper.make_node("MatMul", ["features", "w"], ["mm"]),
         helper.make_node("Add", ["mm", "b"], ["score"])],
        "cxp_integration_test",
        [helper.make_tensor_value_info("features", TensorProto.FLOAT, [-1, 4])],
        [helper.make_tensor_value_info("score", TensorProto.FLOAT, [-1, 1])],
        initializer=[w, b],
    )
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 13)])
    model.ir_version = 8
    model.doc_string = "CX Pulse deterministic integration-test model. Not a production model."
    onnx.checker.check_model(model)
    return model.SerializeToString()


def main() -> None:
    data = build()
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    MODEL_PATH.write_bytes(data)
    manifest = {
        "manifest_schema_version": "1.0",
        "task_id": "integration_test",
        "is_test_model": True,
        "model": {"model_id": "cxp_integration_test", "version": "1"},
        "artifact": {
            "format": "onnx",
            "path": "cxp_integration_test/1/model.onnx",
            "sha256": hashlib.sha256(data).hexdigest(),
            "size_bytes": len(data),
        },
        "backend": {"type": "onnxruntime", "triton_model_name": "cxp_integration_test"},
        "inputs": [{"name": "features", "datatype": "FP32", "shape": [-1, 4]}],
        "outputs": [{"name": "score", "datatype": "FP32", "shape": [-1, 1], "semantics": "score"}],
        "feature_names": FEATURES,
        "preprocessing_version": "none",
        "calibration": "not_applicable",
        "data_version": "test-fixture",
        "test_cases": [
            {"name": "known_vector", "inputs": {"features": [[1, 2, 3, 4]]},
             "expected_outputs": {"score": [[30.5]]}},
            {"name": "zeros_give_bias", "inputs": {"features": [[0, 0, 0, 0]]},
             "expected_outputs": {"score": [[0.5]]}},
        ],
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"wrote {MODEL_PATH} sha256={manifest['artifact']['sha256']}")


if __name__ == "__main__":
    main()
