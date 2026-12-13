import pytest
from pydantic import ValidationError

from app.schemas import CustomerExperience
from app.services.cxi import calculate_cxi, classify_cxi


@pytest.mark.parametrize(
    ("score", "expected"),
    [
        (0, "Critical"),
        (49.9, "Critical"),
        (50, "Severely degraded"),
        (64.9, "Severely degraded"),
        (65, "Degraded"),
        (79.9, "Degraded"),
        (80, "Satisfactory"),
        (89.9, "Satisfactory"),
        (90, "Very good"),
        (100, "Very good"),
        (None, "Unscored"),
    ],
)
def test_classification_boundaries(score, expected) -> None:
    assert classify_cxi(score) == expected


def test_cxi_exact_formula_and_missing_component_handling() -> None:
    assert calculate_cxi(100, 50, 0) == 50
    near_boundary = calculate_cxi(99.9, 90, 80)
    assert near_boundary == pytest.approx(89.96)
    assert classify_cxi(near_boundary) == "Satisfactory"
    assert calculate_cxi(None, 100, 100) is None
    assert calculate_cxi(100, None, 100) is None
    assert calculate_cxi(100, 100, None) is None
    assert calculate_cxi(None, None, None) is None


def test_classification_uses_unrounded_cxi_near_boundary() -> None:
    score = calculate_cxi(89.9, 89.9, 90.1)
    assert score == pytest.approx(89.98)
    assert classify_cxi(score) == "Satisfactory"


def test_customer_experience_contract_rejects_imputed_or_inconsistent_cxi() -> None:
    with pytest.raises(ValidationError):
        CustomerExperience(
            behavior_score=100,
            qos_score=None,
            qoe_score=100,
            cxi_score=100,
            cxi_classification="Very good",
            score_status="scored",
        )
    with pytest.raises(ValidationError):
        CustomerExperience(
            behavior_score=80,
            qos_score=80,
            qoe_score=80,
            cxi_score=80,
            cxi_classification="Degraded",
            score_status="scored",
        )
    result = CustomerExperience(
        behavior_score=100,
        qos_score=50,
        qoe_score=0,
        cxi_score=50,
        cxi_classification="Severely degraded",
        score_status="scored",
    )
    assert result.cxi_score == 50
    missing = CustomerExperience(
        behavior_score=100,
        qos_score=None,
        qoe_score=100,
        cxi_score=None,
        cxi_classification="Unscored",
        score_status="unscored",
    )
    assert missing.cxi_score is None

    near_boundary = CustomerExperience(
        behavior_score=99.9,
        qos_score=90,
        qoe_score=80,
        cxi_score=89.96,
        cxi_classification="Satisfactory",
        score_status="scored",
    )
    assert near_boundary.cxi_classification == "Satisfactory"
