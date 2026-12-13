import json
import logging

import pytest

from app.data.provider import (
    DataProvider,
    MockDataProvider,
    ParquetDataProvider,
    UnsupportedProviderError,
    _apply_incident_impact,
)
from app.main import JsonLogFormatter
from app.services.cxi import calculate_cxi
from app.services.inference import TritonInferenceProvider
from app.settings import Settings


def test_mock_provider_implements_interface_and_returns_synthetic_records() -> None:
    provider = MockDataProvider(Settings(synthetic_seed=55))
    assert isinstance(provider, DataProvider)
    dataset = provider.load()
    assert len(dataset.customers) == 1_000
    assert dataset.metadata["data_mode"] == "synthetic"
    assert dataset.metadata["synthetic_seed"] == 55


def test_real_and_triton_provider_extensions_fail_explicitly() -> None:
    parquet_provider = ParquetDataProvider("not-loaded.parquet")
    triton_provider = TritonInferenceProvider("http://localhost:8001")
    with pytest.raises(UnsupportedProviderError, match="no synthetic/real-data fallback"):
        parquet_provider.load()
    with pytest.raises(UnsupportedProviderError, match="no heuristic or remote fallback"):
        triton_provider.infer("cx-model", {"features": []})


def test_incident_impact_reduces_only_present_qos_and_qoe_components() -> None:
    incidents = [
        {
            "impact": {
                "qos_degradation_points": 10,
                "qoe_degradation_points": 7,
            }
        },
        {
            "impact": {
                "qos_degradation_points": 22,
                "qoe_degradation_points": 16,
            }
        },
    ]
    assert _apply_incident_impact(70, 90, 80, incidents) == (70, 58, 57)
    assert _apply_incident_impact(70, None, 10, incidents) == (70, None, 0)


def test_generated_incidents_match_site_customer_and_observation_impact() -> None:
    dataset = MockDataProvider(Settings(synthetic_seed=55)).load()
    customers = {customer["customer_id"]: customer for customer in dataset.customers}

    for customer in dataset.customers:
        for incident in customer["incidents"]:
            assert incident["customer_id"] == customer["customer_id"]
            assert incident["site_id"] == customer["site_id"]
            assert incident in dataset.incidents

    for customer in dataset.customers:
        for observed_at, indicator in zip(
            (point["observed_at"] for point in customer["indicators"]),
            customer["indicators"],
            strict=True,
        ):
            linked = [
                incident
                for incident in customer["incidents"]
                if incident["impact"]["affected_observation_at"] == observed_at
            ]
            qos_penalty = sum(incident["impact"]["qos_degradation_points"] for incident in linked)
            qoe_penalty = sum(incident["impact"]["qoe_degradation_points"] for incident in linked)
            if indicator["qos_score"] is not None:
                assert indicator["qos_score"] <= 100 - qos_penalty
            if indicator["qoe_score"] is not None:
                assert indicator["qoe_score"] <= 100 - qoe_penalty
            assert indicator["call_drop_rate"] >= qos_penalty / 1_000
            assert indicator["latency_ms"] >= 16 + qos_penalty * 1.5
            assert indicator["median_downlink_mbps"] <= 140 - qos_penalty / 4
            history = next(
                point
                for point in customer["experience_history"]
                if point["observed_at"] == observed_at
            )
            expected_cxi = calculate_cxi(
                indicator["behavior_score"],
                indicator["qos_score"],
                indicator["qoe_score"],
            )
            assert history["cxi_score"] == expected_cxi

    assert set(customers) == {customer["customer_id"] for customer in dataset.customers}


def test_log_formatter_emits_structured_non_customer_log_fields() -> None:
    record = logging.LogRecord(
        name="cx-pulse.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="synthetic_provider_ready",
        args=(),
        exc_info=None,
    )
    serialized = JsonLogFormatter().format(record)
    parsed = json.loads(serialized)
    assert set(parsed) == {"timestamp", "level", "logger", "message"}
    assert parsed["level"] == "INFO"
    assert parsed["message"] == "synthetic_provider_ready"
    assert "CUST-" not in serialized
