from __future__ import annotations

from collections import Counter
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.data.provider import (
    GOVERNORATES,
    INCIDENT_RISK_LOOKBACK_DAYS,
    OBSERVATION_END,
    create_synthetic_dataset,
)
from app.main import app, dataset
from app.services.cxi import calculate_cxi, classify_cxi
from app.settings import Settings

client = TestClient(app)
BASE = "/api/v1"
REQUIRED_ROUTES = {
    "/api/v1/health",
    "/api/v1/overview",
    "/api/v1/customers",
    "/api/v1/customers/{customer_id}",
    "/api/v1/geo/governorates",
    "/api/v1/churn/overview",
    "/api/v1/network/overview",
    "/api/v1/actions",
    "/api/v1/models/health",
}


def test_required_routes_are_registered_and_all_endpoints_work() -> None:
    registered = set(app.openapi()["paths"])
    assert REQUIRED_ROUTES <= registered

    responses = {
        "health": client.get(f"{BASE}/health"),
        "overview": client.get(f"{BASE}/overview"),
        "customers": client.get(f"{BASE}/customers"),
        "customer": client.get(f"{BASE}/customers/CUST-000001"),
        "regions": client.get(f"{BASE}/geo/governorates"),
        "churn": client.get(f"{BASE}/churn/overview"),
        "network": client.get(f"{BASE}/network/overview"),
        "actions": client.get(f"{BASE}/actions"),
        "model_health": client.get(f"{BASE}/models/health"),
    }
    assert all(response.status_code == 200 for response in responses.values())
    assert responses["health"].json()["status"] == "ok"
    expected_overview_fields = {
        "metadata",
        "customer_population",
        "cxi",
        "high_risk",
        "averages",
        "experience_distribution",
        "historical_evolution",
        "leading_churn_factors",
        "regional_performance",
        "proposed_action_count",
    }
    assert set(responses["overview"].json()) == expected_overview_fields
    assert responses["overview"].json()["customer_population"]["total"] == 1_000
    assert responses["customer"].json()["customer"]["customer_id"] == "CUST-000001"
    assert len(responses["regions"].json()["items"]) == 24
    assert responses["network"].json()["total_sites"] == 48
    assert responses["model_health"].json()["status"] == "healthy"
    assert all("metadata" in response.json() for response in responses.values())


def test_customer_list_pagination_search_filter_sort_and_validation() -> None:
    first_page = client.get(f"{BASE}/customers?page=1&page_size=10").json()
    second_page = client.get(f"{BASE}/customers?page=2&page_size=10").json()
    assert first_page["total"] == 1_000
    assert first_page["page"] == 1 and len(first_page["items"]) == 10
    assert first_page["items"][0]["customer_id"] == "CUST-000001"
    assert second_page["items"][0]["customer_id"] == "CUST-000011"
    assert first_page["items"][0]["product"] in {"Mobile", "Maxbox"}
    assert "full_name" not in first_page["items"][0]

    for product in ("Mobile", "Maxbox"):
        result = client.get(f"{BASE}/customers?product={product}&page_size=100").json()
        assert result["total"] > 0
        assert all(item["product"] == product for item in result["items"])

    filtered = client.get(f"{BASE}/customers?governorate=Tunis&product=Mobile&page_size=100").json()
    assert filtered["total"] > 0
    assert all(
        item["governorate"] == "Tunis" and item["product"] == "Mobile" for item in filtered["items"]
    )
    found = client.get(f"{BASE}/customers?q=cust-000001").json()
    assert found["total"] == 1
    assert found["items"][0]["customer_id"] == "CUST-000001"

    descending = client.get(
        f"{BASE}/customers?sort_by=churn_probability&order=desc&page_size=30"
    ).json()["items"]
    probabilities = [item["churn_prediction"]["probability"] for item in descending]
    assert probabilities == sorted(probabilities, reverse=True)

    for query in (
        "page=0",
        "page_size=101",
        "product=Other",
        "governorate=Atlantis",
        "cxi_classification=bad",
        "risk_tier=severe",
        "sort_by=invalid",
        "order=sideways",
    ):
        response = client.get(f"{BASE}/customers?{query}")
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "validation_error" or (
            response.json()["error"]["code"] == "http_error"
        )


def test_customer_detail_contains_history_indicators_complaints_and_linked_incidents() -> None:
    affected_record = next(customer for customer in dataset.customers if customer["incidents"])
    response = client.get(f"{BASE}/customers/{affected_record['customer_id']}")
    assert response.status_code == 200
    customer = response.json()["customer"]
    assert len(customer["indicators"]) == 6
    assert len(customer["experience_history"]) == 6
    for incident in customer["incidents"]:
        assert incident["customer_id"] == customer["customer_id"]
        assert incident["site_id"] == customer["site_id"]
        assert incident["impact"]["qos_degradation_points"] > 0
        assert incident["impact"]["qoe_degradation_points"] > 0
        observation = next(
            item
            for item in customer["indicators"]
            if item["observed_at"] == incident["impact"]["affected_observation_at"]
        )
        history = next(
            item
            for item in customer["experience_history"]
            if item["observed_at"] == incident["impact"]["affected_observation_at"]
        )
        assert history["cxi_score"] == calculate_cxi(
            observation["behavior_score"],
            observation["qos_score"],
            observation["qoe_score"],
        )
    for complaint in customer["complaints"]:
        assert complaint["customer_id"] == customer["customer_id"]
        assert complaint["site_id"] == customer["site_id"]
    missing = client.get(f"{BASE}/customers/CUST-999999")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "not_found"


def test_overview_and_region_aggregates_match_customer_records() -> None:
    overview = client.get(f"{BASE}/overview").json()
    regions = client.get(f"{BASE}/geo/governorates").json()["items"]
    customers = [
        item
        for page in range(1, 11)
        for item in client.get(f"{BASE}/customers?page={page}&page_size=100").json()["items"]
    ]
    assert len(customers) == overview["customer_population"]["total"] == 1_000
    assert len(overview["historical_evolution"]) == 6
    period_scores = {
        record["customer_id"]: [
            point["cxi_score"]
            for point in record["experience_history"]
            if point["cxi_score"] is not None
        ]
        for record in dataset.customers
    }
    evaluated_scores = {
        customer_id: sum(scores) / len(scores)
        for customer_id, scores in period_scores.items()
        if scores
    }
    observed_classifications = Counter(classify_cxi(score) for score in evaluated_scores.values())
    assert {
        item["classification"]: item["count"] for item in overview["experience_distribution"]
    } == {
        classification: observed_classifications.get(classification, 0)
        for classification in {
            item["classification"] for item in overview["experience_distribution"]
        }
    }

    scores = list(evaluated_scores.values())
    assert overview["customer_population"]["evaluated"] == len(scores)
    assert overview["cxi"]["score"] == sum(scores) / len(scores)
    assert overview["cxi"]["classification"] in {
        "Very good",
        "Satisfactory",
        "Degraded",
        "Severely degraded",
        "Critical",
    }
    risk_count = sum(item["churn_prediction"]["high_risk"] for item in customers)
    assert overview["high_risk"]["count"] == risk_count
    assert overview["high_risk"]["percentage"] == round(risk_count / 1_000 * 100, 1)
    qos_scores = [
        point["qos_score"]
        for record in dataset.customers
        for point in record["indicators"]
        if point["qos_score"] is not None
    ]
    qoe_scores = [
        point["qoe_score"]
        for record in dataset.customers
        for point in record["indicators"]
        if point["qoe_score"] is not None
    ]
    assert overview["averages"]["qos"] == round(sum(qos_scores) / len(qos_scores), 1)
    assert overview["averages"]["qoe"] == round(sum(qoe_scores) / len(qoe_scores), 1)
    assert sum(item["customer_count"] for item in regions) == 1_000
    assert (
        sum(item["high_risk_customer_count"] for item in regions)
        == (overview["high_risk"]["count"])
    )
    regional_customers = Counter(item["governorate"] for item in customers)
    assert {
        item["governorate"]: item["customer_count"] for item in overview["regional_performance"]
    } == dict(regional_customers)
    regional_scores: dict[str, list[float]] = {}
    for customer in dataset.customers:
        score = evaluated_scores.get(customer["customer_id"])
        if score is not None:
            regional_scores.setdefault(customer["governorate"], []).append(score)
    assert {item["governorate"]: item["cxi"] for item in overview["regional_performance"]} == {
        governorate: sum(values) / len(values) for governorate, values in regional_scores.items()
    }
    assert {item["governorate"]: item["cxi_average"] for item in regions} == {
        item["governorate"]: item["cxi"] for item in overview["regional_performance"]
    }
    assert sum(item["customer_count"] for item in overview["regional_performance"]) == 1_000
    assert overview["proposed_action_count"] > 0
    assert {item["governorate"] for item in regions} == set(GOVERNORATES)
    assert overview["metadata"]["data_mode"] == "synthetic"
    assert overview["metadata"]["synthetic_seed"] == 20261213
    assert [point["month"] for point in overview["historical_evolution"]] == [
        dataset.customers[0]["experience_history"][index]["observed_at"].strftime("%Y-%m")
        for index in range(6)
    ]

    factor_counts: Counter[str] = Counter()
    for customer in customers:
        factor_counts.update(
            {
                attribution["feature"]
                for attribution in customer["churn_prediction"]["feature_attributions"]
                if attribution["direction"] == "increases_risk" and attribution["contribution"] > 0
            }
        )
    assert {
        item["factor"]: item["customer_count"] for item in overview["leading_churn_factors"]
    } == dict(factor_counts)


def test_overview_filters_retain_contract_and_aggregate_selected_cohort() -> None:
    default = client.get(f"{BASE}/overview").json()
    expected_shape = set(default)
    for query in ("period=1m", "period=3m", "period=6m", "product=Maxbox", "governorate=Tunis"):
        response = client.get(f"{BASE}/overview?{query}")
        assert response.status_code == 200
        assert set(response.json()) == expected_shape

    one_month = client.get(f"{BASE}/overview?period=1m").json()
    three_months = client.get(f"{BASE}/overview?period=3m").json()
    assert len(one_month["historical_evolution"]) == 1
    assert len(three_months["historical_evolution"]) == 3
    latest_scores = [
        record["experience_history"][-1]["cxi_score"]
        for record in dataset.customers
        if record["experience_history"][-1]["cxi_score"] is not None
    ]
    assert one_month["cxi"]["score"] == sum(latest_scores) / len(latest_scores)
    latest_qos = [
        record["indicators"][-1]["qos_score"]
        for record in dataset.customers
        if record["indicators"][-1]["qos_score"] is not None
    ]
    assert one_month["averages"]["qos"] == round(sum(latest_qos) / len(latest_qos), 1)

    maxbox = client.get(f"{BASE}/overview?product=Maxbox").json()
    maxbox_page = client.get(f"{BASE}/customers?product=Maxbox&page_size=100").json()
    assert maxbox["customer_population"]["total"] == maxbox_page["total"]
    assert all(item["product"] == "Maxbox" for item in maxbox_page["items"])
    tunis = client.get(f"{BASE}/overview?governorate=Tunis").json()
    assert len(tunis["regional_performance"]) == 1
    assert tunis["regional_performance"][0]["governorate"] == "Tunis"
    assert (
        tunis["customer_population"]["total"] == tunis["regional_performance"][0]["customer_count"]
    )
    maxbox_tunis = client.get(f"{BASE}/overview?product=Maxbox&governorate=Tunis").json()
    assert (
        0 < maxbox_tunis["customer_population"]["total"] < (tunis["customer_population"]["total"])
    )
    assert client.get(f"{BASE}/overview?period=12m").status_code == 422
    assert client.get(f"{BASE}/overview?governorate=Atlantis").status_code == 422
    assert client.get(f"{BASE}/geo/governorates?period=12m").status_code == 422


def test_churn_network_and_action_aggregates_and_relationships() -> None:
    churn = client.get(f"{BASE}/churn/overview").json()
    overview = client.get(f"{BASE}/overview").json()
    assert churn["total_customers"] == 1_000
    assert churn["high_risk_count"] == overview["high_risk"]["count"]
    assert sum(churn["risk_tier_counts"].values()) == 1_000
    assert churn["threshold"] == 0.70

    network = client.get(f"{BASE}/network/overview").json()
    assert network["total_sites"] == 48
    assert network["total_cells"] == 96
    assert network["total_incidents"] == 72
    site_ids = {site["site_id"] for site in network["sites"]}
    assert all(link["source_site_id"] in site_ids for link in network["links"])
    assert all(link["target_site_id"] in site_ids for link in network["links"])
    assert all(
        sum(cell["customer_count"] for cell in site["cells"]) == site["customer_count"]
        for site in network["sites"]
    )
    assert any(site["status"] in {"degraded", "outage"} for site in network["sites"])
    assert all(
        site["incident_count"]
        == sum(incident["site_id"] == site["site_id"] for incident in dataset.incidents)
        for site in network["sites"]
    )

    actions = client.get(f"{BASE}/actions?page_size=100").json()
    assert actions["total"] > 0
    assert actions["total"] == overview["proposed_action_count"]
    assert len(actions["items"]) == 100
    assert all(
        action["customer_id"] is not None or action["site_id"] is not None
        for action in actions["items"]
    )
    filtered = client.get(f"{BASE}/actions?scope=site&priority=high&page_size=100").json()
    assert all(
        action["scope"] == "site" and action["priority"] == "high" for action in filtered["items"]
    )

    customer_actions = {
        action["customer_id"]: action for action in dataset.actions if action["scope"] == "customer"
    }
    for customer in dataset.customers:
        if customer["churn_prediction"]["high_risk"]:
            assert customer["customer_id"] in customer_actions
        risk_incident_count = sum(
            incident["status"] == "open"
            or incident["started_at"]
            >= OBSERVATION_END - timedelta(days=INCIDENT_RISK_LOOKBACK_DAYS)
            for incident in customer["incidents"]
        )
        incident_attribution = next(
            item
            for item in customer["churn_prediction"]["feature_attributions"]
            if item["feature"] == "network_incidents"
        )
        assert incident_attribution["contribution"] == round(
            min(0.8, risk_incident_count * 0.12), 3
        )
        assert incident_attribution["direction"] == (
            "increases_risk" if risk_incident_count else "neutral"
        )


def test_global_filters_apply_to_geography_churn_network_and_actions() -> None:
    query = "product=Mobile&governorate=Tunis&period=1m"
    overview = client.get(f"{BASE}/overview?{query}").json()
    cohort_size = overview["customer_population"]["total"]
    region = client.get(f"{BASE}/geo/governorates?{query}").json()["items"]
    assert len(region) == 1
    assert region[0]["governorate"] == "Tunis"
    assert region[0]["customer_count"] == cohort_size
    assert region[0]["product_distribution"] == {"Mobile": cohort_size, "Maxbox": 0}

    churn = client.get(f"{BASE}/churn/overview?{query}").json()
    assert churn["total_customers"] == cohort_size
    assert churn["high_risk_count"] == overview["high_risk"]["count"]

    network = client.get(f"{BASE}/network/overview?{query}").json()
    assert network["total_sites"] == 1
    assert network["total_cells"] == 2
    assert network["sites"][0]["governorate"] == "Tunis"
    assert network["sites"][0]["customer_count"] == cohort_size

    actions = client.get(f"{BASE}/actions?{query}&page_size=100").json()
    assert all(
        action["governorate"] == "Tunis" and (action["product"] in {None, "Mobile"})
        for action in actions["items"]
    )
    assert client.get(f"{BASE}/churn/overview?governorate=Atlantis").status_code == 422
    assert client.get(f"{BASE}/network/overview?governorate=Atlantis").status_code == 422
    assert client.get(f"{BASE}/actions?governorate=Atlantis").status_code == 422


def test_synthetic_dataset_is_seeded_and_configuration_is_applied() -> None:
    first = create_synthetic_dataset(Settings(synthetic_seed=77))
    repeated = create_synthetic_dataset(Settings(synthetic_seed=77))
    changed = create_synthetic_dataset(Settings(synthetic_seed=78))
    assert first.customers == repeated.customers
    assert first.sites == repeated.sites
    assert first.incidents == repeated.incidents
    assert first.actions == repeated.actions
    assert first.customers != changed.customers

    high_threshold = create_synthetic_dataset(
        Settings(synthetic_seed=77, churn_high_risk_threshold=1.0)
    )
    assert not any(
        customer["churn_prediction"]["high_risk"] for customer in high_threshold.customers
    )
    shorter_horizon = create_synthetic_dataset(
        Settings(synthetic_seed=77, churn_prediction_horizon_days=30)
    )
    assert all(
        short["churn_prediction"]["probability"] <= normal["churn_prediction"]["probability"]
        for short, normal in zip(shorter_horizon.customers, first.customers, strict=True)
    )


def test_settings_use_compose_environment_names_and_reject_real_data(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATA_MODE", "synthetic")
    monkeypatch.setenv("SYNTHETIC_SEED", "123")
    monkeypatch.setenv("CHURN_PREDICTION_HORIZON_DAYS", "45")
    monkeypatch.setenv("CHURN_HIGH_RISK_THRESHOLD", "0.8")
    monkeypatch.setenv("LOG_LEVEL", "debug")
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:3000,https://cx.example.test")
    configured = Settings(_env_file=None)
    assert configured.synthetic_seed == 123
    assert configured.churn_prediction_horizon_days == 45
    assert configured.churn_high_risk_threshold == 0.8
    assert configured.log_level == "DEBUG"
    assert configured.cors_origins == [
        "http://localhost:3000",
        "https://cx.example.test",
    ]

    monkeypatch.setenv("DATA_MODE", "production")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
