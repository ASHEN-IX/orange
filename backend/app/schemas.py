from __future__ import annotations

from datetime import datetime
from math import isclose
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.services.cxi import CXIClassification, calculate_cxi, classify_cxi

Product = Literal["Mobile", "Maxbox"]
RiskTier = Literal["high", "moderate", "low"]
ActionPriority = Literal["critical", "high", "medium", "low"]
ActionScope = Literal["customer", "site", "regional"]


class ResponseMetadata(BaseModel):
    data_mode: Literal["synthetic"] = "synthetic"
    provenance: str = "Deterministic synthetic demonstration records; no production/customer data."
    evaluation_timestamp: datetime
    observation_period_start: datetime
    observation_period_end: datetime
    model_version: str
    schema_version: str
    synthetic_seed: int


class FeatureAttribution(BaseModel):
    feature: str
    contribution: float = Field(ge=-1, le=1)
    direction: Literal["increases_risk", "decreases_risk", "neutral"]


class CustomerExperience(BaseModel):
    behavior_score: float | None = Field(default=None, ge=0, le=100)
    qos_score: float | None = Field(default=None, ge=0, le=100)
    qoe_score: float | None = Field(default=None, ge=0, le=100)
    cxi_score: float | None = Field(default=None, ge=0, le=100)
    cxi_classification: CXIClassification
    score_status: Literal["scored", "unscored"]

    @model_validator(mode="after")
    def validate_cxi_derivation(self) -> CustomerExperience:
        components = (self.behavior_score, self.qos_score, self.qoe_score)
        if any(value is None for value in components):
            if (
                self.cxi_score is not None
                or self.cxi_classification != "Unscored"
                or self.score_status != "unscored"
            ):
                raise ValueError("Missing CXI components must produce an unscored null CXI.")
            return self
        expected = calculate_cxi(*components)
        expected_classification = classify_cxi(expected)
        if (
            self.cxi_score is None
            or not isclose(self.cxi_score, expected, abs_tol=1e-12)
            or self.cxi_classification != expected_classification
            or self.score_status != "scored"
        ):
            raise ValueError("CXI score and classification must match the specified formula.")
        return self


class ChurnPrediction(BaseModel):
    probability: float = Field(ge=0, le=1)
    risk_tier: RiskTier
    high_risk: bool
    prediction_horizon_days: int = Field(ge=1)
    feature_attributions: list[FeatureAttribution]


class IndicatorObservation(BaseModel):
    observed_at: datetime
    behavior_score: float | None = Field(default=None, ge=0, le=100)
    qos_score: float | None = Field(default=None, ge=0, le=100)
    qoe_score: float | None = Field(default=None, ge=0, le=100)
    call_drop_rate: float = Field(ge=0, le=1)
    median_downlink_mbps: float = Field(ge=0)
    latency_ms: float = Field(ge=0)


class ExperienceHistoryPoint(BaseModel):
    observed_at: datetime
    cxi_score: float | None = Field(default=None, ge=0, le=100)
    cxi_classification: CXIClassification
    score_status: Literal["scored", "unscored"]


class Complaint(BaseModel):
    complaint_id: str
    customer_id: str
    site_id: str
    category: str
    status: Literal["open", "in_progress", "resolved"]
    created_at: datetime


class IncidentImpact(BaseModel):
    affected_observation_at: datetime
    qos_degradation_points: float = Field(ge=0)
    qoe_degradation_points: float = Field(ge=0)


class Incident(BaseModel):
    incident_id: str
    site_id: str
    customer_id: str
    category: str
    severity: Literal["minor", "major", "critical"]
    status: Literal["open", "resolved"]
    started_at: datetime
    resolved_at: datetime | None = None
    impact: IncidentImpact


class Customer(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    customer_id: str = Field(pattern=r"^CUST-\d{6}$")
    product: Product
    governorate: str
    site_id: str
    experience: CustomerExperience
    churn_prediction: ChurnPrediction
    observed_at: datetime


class CustomerDetail(Customer):
    indicators: list[IndicatorObservation]
    experience_history: list[ExperienceHistoryPoint]
    complaints: list[Complaint]
    incidents: list[Incident]


class CustomerDetailResponse(BaseModel):
    customer: CustomerDetail
    metadata: ResponseMetadata


class RegionStatistics(BaseModel):
    governorate: str
    customer_count: int = Field(ge=0)
    scored_customer_count: int = Field(ge=0)
    unscored_customer_count: int = Field(ge=0)
    cxi_average: float | None = Field(default=None, ge=0, le=100)
    qos_average: float | None = None
    qoe_average: float | None = None
    complaint_count: int = 0
    cxi_classifications: dict[CXIClassification, int]
    product_distribution: dict[Product, int]
    high_risk_customer_count: int = Field(ge=0)
    site_count: int = Field(ge=0)
    incident_count: int = Field(ge=0)


class NetworkCell(BaseModel):
    cell_id: str
    technology: Literal["4G", "5G"]
    status: Literal["operational", "degraded", "outage"]
    customer_count: int = Field(ge=0)


class NetworkSite(BaseModel):
    site_id: str
    governorate: str
    latitude: float = Field(ge=30, le=38)
    longitude: float = Field(ge=7, le=12)
    status: Literal["operational", "degraded", "outage"]
    customer_count: int = Field(ge=0)
    cxi_average: float | None = Field(default=None, ge=0, le=100)
    incident_count: int = Field(ge=0)
    qos_average: float | None = None
    qoe_average: float | None = None
    cells: list[NetworkCell]


class NetworkLink(BaseModel):
    source_site_id: str
    target_site_id: str
    status: Literal["operational", "degraded"]


class RecommendedAction(BaseModel):
    action_id: str
    scope: ActionScope
    customer_id: str | None = None
    site_id: str | None = None
    governorate: str | None = None
    product: Product | None = None
    title: str
    rationale: str
    priority: ActionPriority
    expected_cxi_impact: float = Field(ge=0, le=100)
    status: Literal["recommended", "in_progress", "completed"]
    generated_at: datetime
    model_version: str


class CustomerPopulation(BaseModel):
    total: int
    evaluated: int


class CXISummary(BaseModel):
    score: float | None
    classification: CXIClassification | None


class HighRiskSummary(BaseModel):
    count: int
    percentage: float


class ExperienceAverages(BaseModel):
    qos: float | None
    qoe: float | None


class ExperienceDistributionEntry(BaseModel):
    classification: CXIClassification
    count: int


class HistoricalEvolutionEntry(BaseModel):
    month: str
    cxi: float | None
    qos: float | None
    qoe: float | None


class LeadingChurnFactor(BaseModel):
    factor: str
    customer_count: int


class RegionalPerformance(BaseModel):
    governorate: str
    customer_count: int
    cxi: float | None
    high_risk_count: int


class OverviewResponse(BaseModel):
    customer_population: CustomerPopulation
    cxi: CXISummary
    high_risk: HighRiskSummary
    averages: ExperienceAverages
    experience_distribution: list[ExperienceDistributionEntry]
    historical_evolution: list[HistoricalEvolutionEntry]
    leading_churn_factors: list[LeadingChurnFactor]
    regional_performance: list[RegionalPerformance]
    proposed_action_count: int
    metadata: ResponseMetadata


class GovernoratesResponse(BaseModel):
    items: list[RegionStatistics]
    metadata: ResponseMetadata


class ChurnOverviewResponse(BaseModel):
    total_customers: int
    high_risk_count: int
    high_risk_share: float
    average_probability: float
    threshold: float
    prediction_horizon_days: int
    risk_tier_counts: dict[RiskTier, int]
    top_attributions: list[FeatureAttribution]
    metadata: ResponseMetadata


class NetworkOverviewResponse(BaseModel):
    sites: list[NetworkSite]
    links: list[NetworkLink]
    total_sites: int
    total_cells: int
    total_incidents: int
    metadata: ResponseMetadata


class ModelHealthResponse(BaseModel):
    status: Literal["healthy"]
    mode: Literal["synthetic_rules"]
    experience_scoring_model: str
    churn_prediction_model: str
    churn_horizon_days: int
    high_risk_threshold: float
    last_evaluation: datetime
    metadata: ResponseMetadata


class HealthResponse(BaseModel):
    status: Literal["ok"]
    metadata: ResponseMetadata


class PaginatedResponse[T](BaseModel):
    items: list[T]
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)
    total: int = Field(ge=0)
    total_pages: int = Field(ge=0)
    metadata: ResponseMetadata


class ErrorBody(BaseModel):
    code: str
    message: str
    details: list[dict[str, str | int]] = Field(default_factory=list)


class ErrorResponse(BaseModel):
    error: ErrorBody
    metadata: ResponseMetadata


class ComplaintOverviewResponse(BaseModel):
    total_complaints: int
    affected_customers: int
    recurring_customers: int
    categories: dict[str, int]
    statuses: dict[str, int]
    items: list[Complaint]
    metadata: ResponseMetadata
