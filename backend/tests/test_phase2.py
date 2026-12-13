"""Phase 2 analytics must reconcile with the deterministic customer population."""

import json
import unicodedata
from collections import Counter
from datetime import timedelta
from pathlib import Path

from test_api import BASE, client, dataset

from app.data.provider import GOVERNORATES


def test_complaint_aggregates_filter_and_recurrence():
    for period, product, region in [
        ("6m", None, None),
        ("1m", "Mobile", "Tunis"),
        ("3m", "Maxbox", None),
    ]:
        params = {"period": period}
        if product:
            params["product"] = product
        if region:
            params["governorate"] = region
        response = client.get(f"{BASE}/complaints/overview", params=params)
        assert response.status_code == 200
        payload = response.json()
        cutoff = dataset.metadata["observation_period_end"] - timedelta(days=30 * int(period[0]))
        expected = [
            complaint
            for c in dataset.customers
            if (not product or c["product"] == product)
            and (not region or c["governorate"] == region)
            for complaint in c["complaints"]
            if complaint["created_at"] >= cutoff
        ]
        assert payload["total_complaints"] == len(expected)
        assert payload["categories"] == dict(Counter(c["category"] for c in expected))
        assert payload["affected_customers"] == len({c["customer_id"] for c in expected})
        repeated = Counter((c["customer_id"], c["category"]) for c in expected)
        assert payload["recurring_customers"] == len(
            {customer for (customer, _), n in repeated.items() if n > 1}
        )
    assert client.get(f"{BASE}/complaints/overview?governorate=Atlantis").status_code == 422
    assert client.get(f"{BASE}/complaints/overview?period=12m").status_code == 422


def test_regional_map_metrics_reconcile_with_national_metrics():
    for period in ("1m", "3m", "6m"):
        regions = client.get(f"{BASE}/geo/governorates?period={period}").json()["items"]
        overview = client.get(f"{BASE}/overview?period={period}").json()
        assert (
            sum(r["scored_customer_count"] for r in regions)
            == overview["customer_population"]["evaluated"]
        )
        assert (
            sum(r["complaint_count"] for r in regions)
            == client.get(f"{BASE}/complaints/overview?period={period}").json()["total_complaints"]
        )
        for r in regions:
            subset = client.get(
                f"{BASE}/overview?period={period}&governorate={r['governorate']}"
            ).json()
            assert r["qos_average"] == subset["averages"]["qos"]
            assert r["qoe_average"] == subset["averages"]["qoe"]
            assert sum(r["cxi_classifications"].values()) == r["customer_count"]
            below65 = (
                r["cxi_classifications"]["Severely degraded"] + r["cxi_classifications"]["Critical"]
            )
            assert 0 <= below65 <= r["scored_customer_count"]
    from app.routes import _component_average

    assert _component_average([], "6m", "qos_score") is None
    assert _component_average([], "1m", "qoe_score") is None
    sites = client.get(f"{BASE}/network/overview?product=Mobile&period=1m").json()["sites"]
    assert all("qos_average" in s and "qoe_average" in s for s in sites)


def test_bundled_boundaries_cover_all_24_api_governorates():
    root = Path(__file__).resolve().parents[2]
    boundary = json.loads(
        (root / "frontend/public/geo/geoBoundaries-TUN-ADM1_simplified.geojson").read_text()
    )

    def normalize(value):
        value = "".join(
            c for c in unicodedata.normalize("NFD", value).lower() if c.isascii() and c.isalpha()
        )
        return "kef" if value == "elkef" else value

    assert boundary["type"] == "FeatureCollection"
    assert len(boundary["features"]) == 24
    assert {normalize(f["properties"]["shapeName"]) for f in boundary["features"]} == {
        normalize(g) for g in GOVERNORATES
    }

    def coordinates(value):
        if isinstance(value[0], (int, float)):
            assert 7 <= value[0] <= 12 and 30 <= value[1] <= 38
        else:
            for child in value:
                coordinates(child)

    for f in boundary["features"]:
        assert f["geometry"]["type"] in {"Polygon", "MultiPolygon"}
        coordinates(f["geometry"]["coordinates"])
