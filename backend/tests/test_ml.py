from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import httpx
import numpy as np
import pytest

from app.data.provider import create_synthetic_dataset
from app.ml.batch import BatchRunner
from app.ml.errors import (
    InferenceTimeoutError,
    InvalidInputError,
    ManifestError,
    ModelUnavailableError,
)
from app.ml.manifest import load_manifest, parse_manifest, verify_artifact
from app.ml.online import OnlineInference
from app.ml.qoe import DEFAULT_FORMULA, correlation_report, score_qoe
from app.ml.registry import ModelRegistry
from app.settings import Settings

ROOT = Path(__file__).resolve().parents[2]
REPO = ROOT / "model_repository"
MANIFEST = REPO / "manifests" / "cxp_integration_test.manifest.json"


def triton_mock(fail: str | None = None) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if fail == "down":
            raise httpx.ConnectError("refused")
        if path == "/v2/health/ready":
            return httpx.Response(200)
        if path == "/v2/models/cxp_integration_test/ready":
            return httpx.Response(200 if fail != "notready" else 400)
        if path == "/v2/models/cxp_integration_test":
            return httpx.Response(
                200,
                json={
                    "name": "cxp_integration_test",
                    "inputs": [{"name": "features", "datatype": "FP32", "shape": [-1, 4]}],
                    "outputs": [{"name": "score", "datatype": "FP32", "shape": [-1, 1]}],
                },
            )
        if path.endswith("/infer"):
            if fail == "timeout":
                raise httpx.ReadTimeout("test deadline exceeded", request=request)
            body = json.loads(request.content)
            x = np.array(body["inputs"][0]["data"], dtype=np.float32).reshape(
                body["inputs"][0]["shape"]
            )
            y = x @ np.array([[1], [2], [3], [4]], dtype=np.float32) + 0.5
            return httpx.Response(
                200,
                json={
                    "outputs": [
                        {
                            "name": "score",
                            "datatype": "FP32",
                            "shape": list(y.shape),
                            "data": y.reshape(-1).tolist(),
                        }
                    ]
                },
            )
        return httpx.Response(404)

    return httpx.MockTransport(handler)


def settings(tmp_path: Path, **kw) -> Settings:
    return Settings(
        model_repository_path=str(REPO),
        feature_store_path=str(tmp_path / "features"),
        prediction_store_path=str(tmp_path / "preds"),
        triton_enabled=True,
        **kw,
    )


def test_integration_manifest_valid_and_checksummed():
    manifest = load_manifest(MANIFEST)
    verify_artifact(manifest, REPO)
    assert manifest.is_test_model


def test_manifest_rejects_pickle_and_traversal():
    raw = json.loads(MANIFEST.read_text())
    for fmt, path in (("pickle", "a/model.onnx"), ("onnx", "../x.onnx"), ("onnx", "m/model.pkl")):
        bad = json.loads(json.dumps(raw))
        bad["artifact"]["format"], bad["artifact"]["path"] = fmt, path
        with pytest.raises(ManifestError):
            parse_manifest(bad)


def test_checksum_mismatch_detected(tmp_path):
    shutil.copytree(REPO, tmp_path / "repo")
    (tmp_path / "repo/cxp_integration_test/1/model.onnx").write_bytes(b"tampered")
    with pytest.raises(ManifestError):
        verify_artifact(load_manifest(MANIFEST), tmp_path / "repo")


def test_triton_integration_model_end_to_end_mocked(tmp_path):
    reg = ModelRegistry(settings(tmp_path), transport=triton_mock())
    online = OnlineInference(reg, reg.settings, create_synthetic_dataset(reg.settings))
    out = online.integration_test([1, 2, 3, 4])
    assert out["output"] == pytest.approx(30.5)
    assert out["is_test_model"] is True and out["source"] == "synthetic"
    assert out["provider"] == "triton"


def test_triton_down_is_unavailable_not_silent(tmp_path):
    reg = ModelRegistry(settings(tmp_path), transport=triton_mock("down"))
    online = OnlineInference(reg, reg.settings, create_synthetic_dataset(reg.settings))
    with pytest.raises(ModelUnavailableError):
        online.integration_test([1, 2, 3, 4])
    assert reg.get("integration_test").status().state == "unavailable"


def test_invalid_input_rejected(tmp_path):
    reg = ModelRegistry(settings(tmp_path), transport=triton_mock())
    online = OnlineInference(reg, reg.settings, create_synthetic_dataset(reg.settings))
    with pytest.raises(InvalidInputError):
        online.integration_test([1, 2, 3])
    with pytest.raises(InvalidInputError):
        online.integration_test([1, 2, 3, float("nan")])


def test_triton_inference_timeout_is_explicit(tmp_path):
    reg = ModelRegistry(settings(tmp_path), transport=triton_mock("timeout"))
    online = OnlineInference(reg, reg.settings, create_synthetic_dataset(reg.settings))
    with pytest.raises(InferenceTimeoutError):
        online.integration_test([1, 2, 3, 4])


def test_real_provider_without_manifest_never_falls_back(tmp_path):
    reg = ModelRegistry(settings(tmp_path, churn_prediction_provider="triton"))
    rt = reg.get("churn_prediction")
    assert rt.source != "synthetic"
    assert rt.status().state in {"error", "unavailable"}
    online = OnlineInference(reg, reg.settings, create_synthetic_dataset(reg.settings))
    with pytest.raises(ModelUnavailableError):
        online.churn("CUST-000001", None)


def test_tasks_activate_independently(tmp_path):
    reg = ModelRegistry(
        settings(
            tmp_path, churn_prediction_provider="unavailable", contact_typology_provider="synthetic"
        )
    )
    assert reg.get("churn_prediction").status().state == "unavailable"
    assert reg.get("contact_typology").status().state == "ready"


def test_synthetic_online_paths(tmp_path):
    reg = ModelRegistry(settings(tmp_path))
    ds = create_synthetic_dataset(reg.settings)
    online = OnlineInference(reg, reg.settings, ds)
    churn = online.churn(ds.customers[0]["customer_id"], None)
    assert churn["source"] == "synthetic" and churn["calibrated"] is False
    assert (
        "probability" not in churn["label"].lower() or "not a calibrated" in churn["label"].lower()
    )
    contact = online.contact(
        {
            "contact_hour": 10,
            "contact_duration_s": 200,
            "prior_contacts_30d": 1,
            "tenure_months": 12,
            "open_incidents": 0,
            "product_code": 1,
        }
    )
    assert contact["source"] == "synthetic"
    assert abs(contact["confidence"]) <= 1
    with pytest.raises(InvalidInputError):
        online.contact({"contact_hour": 10})


def test_batch_publish_atomic_and_aggregates(tmp_path):
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/make_feature_fixtures.py"),
            "--out",
            str(tmp_path / "features"),
            "--rows",
            "60",
        ],
        check=True,
        capture_output=True,
    )
    reg = ModelRegistry(settings(tmp_path))
    runner = BatchRunner(reg, reg.settings)
    summary = runner.run("churn_prediction", batch_size=7)
    assert summary["row_count"] > 0 and summary["batch_count"] > 1
    ranked = runner.rankings("churn_prediction", limit=5)
    scores = [i["score"] for i in ranked["items"]]
    assert scores == sorted(scores, reverse=True)
    assert ranked["aggregates"]["national"]["n"] == summary["row_count"]
    assert not list((tmp_path / "preds/churn_prediction/staging").glob("*"))
    typ = runner.run("contact_typology", batch_size=25)
    assert typ["row_count"] == 60


def test_batch_rejects_unavailable_and_bad_schema(tmp_path):
    reg = ModelRegistry(settings(tmp_path, churn_prediction_provider="unavailable"))
    with pytest.raises(ModelUnavailableError):
        BatchRunner(reg, reg.settings).run("churn_prediction")
    reg2 = ModelRegistry(settings(tmp_path))
    with pytest.raises(ModelUnavailableError):  # no feature dataset yet
        BatchRunner(reg2, reg2.settings).run("churn_prediction")


def test_qoe_formula_missing_and_invalid():
    full = score_qoe(
        DEFAULT_FORMULA, {"median_downlink_mbps": 100, "latency_ms": 20, "call_drop_rate": 0}
    )
    assert full["score"] == 100 and full["provisional"] is True
    partial = score_qoe(DEFAULT_FORMULA, {"median_downlink_mbps": 50.5, "latency_ms": 110})
    assert partial["status"] == "scored" and partial["missing_components"] == ["call_drops"]
    none = score_qoe(DEFAULT_FORMULA, {})
    assert none["score"] is None and none["status"] == "unscored"
    with pytest.raises(InvalidInputError):
        score_qoe(DEFAULT_FORMULA, {"latency_ms": "fast"})


def test_correlation_sign_flip():
    rep = correlation_report([1, 2, 3, 4, 5], [5, 4, 3, 2, 1])
    assert rep["pearson_sign_flipped"] == pytest.approx(1.0)
    assert rep["spearman_sign_flipped"] == pytest.approx(1.0)


def test_integration_uses_manifest_tensor_names(tmp_path):
    """FIL's fixed tensor names must reach Triton through the existing API path."""
    raw = json.loads(MANIFEST.read_text())
    raw["inputs"][0]["name"] = "input__0"
    raw["outputs"][0]["name"] = "output__0"
    raw["test_cases"] = []
    manifest_path = tmp_path / "fil-names.manifest.json"
    manifest_path.write_text(json.dumps(raw))

    def handler(request):
        if request.url.path.endswith("/infer"):
            body = json.loads(request.content)
            assert body["inputs"][0]["name"] == "input__0"
            assert body["inputs"][0]["shape"] == [1, 4]
            return httpx.Response(200, json={"outputs": [{"name": "output__0",
                "datatype": "FP32", "shape": [1, 1], "data": [1.0]}]})
        if request.url.path == "/v2/models/cxp_integration_test":
            return httpx.Response(200, json={"inputs": raw["inputs"], "outputs": raw["outputs"]})
        return httpx.Response(200)

    reg = ModelRegistry(settings(tmp_path, integration_test_manifest=str(manifest_path)),
                        transport=httpx.MockTransport(handler))
    online = OnlineInference(reg, reg.settings, create_synthetic_dataset(reg.settings))
    out = online.integration_test([1, 2, 3, 4])
    assert out["output"] == 1.0
    assert out["is_test_model"] is True
