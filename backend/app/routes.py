from __future__ import annotations

import logging
from collections import Counter, defaultdict
from datetime import timedelta
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query

from app.data.provider import (
    CLASSIFICATIONS,
    GOVERNORATES,
    PRODUCTS,
    Dataset,
)
from app.schemas import (
    ActionPriority,
    ActionScope,
    ChurnOverviewResponse,
    ComplaintOverviewResponse,
    Customer,
    CustomerDetail,
    CustomerDetailResponse,
    CustomerPopulation,
    CXIClassification,
    CXISummary,
    ExperienceAverages,
    ExperienceDistributionEntry,
    FeatureAttribution,
    GovernoratesResponse,
    HealthResponse,
    HighRiskSummary,
    HistoricalEvolutionEntry,
    LeadingChurnFactor,
    ModelHealthResponse,
    NetworkOverviewResponse,
    NetworkSite,
    OverviewResponse,
    PaginatedResponse,
    Product,
    RecommendedAction,
    RegionalPerformance,
    RegionStatistics,
    ResponseMetadata,
    RiskTier,
)
from app.services.cxi import classify_cxi
from app.settings import Settings

logger = logging.getLogger(__name__)


def _metadata(dataset: Dataset) -> ResponseMetadata:
    return ResponseMetadata(**dataset.metadata)


def _page(
    items: list[dict[str, Any]],
    page: int,
    page_size: int,
    metadata: ResponseMetadata,
) -> dict[str, Any]:
    total = len(items)
    start = (page - 1) * page_size
    return {
        "items": items[start : start + page_size],
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_pages": (total + page_size - 1) // page_size,
        "metadata": metadata,
    }


def _is_in_period(observed_at: Any, period: str, dataset: Dataset) -> bool:
    cutoff = dataset.metadata["observation_period_end"] - timedelta(days=30 * int(period[0]))
    return observed_at >= cutoff


def _filtered_customers(
    dataset: Dataset,
    product: Product | None,
    governorate: str | None,
    period: str,
) -> list[dict[str, Any]]:
    return [
        customer
        for customer in dataset.customers
        if (not product or customer["product"] == product)
        and (not governorate or customer["governorate"].casefold() == governorate.casefold())
        and _is_in_period(customer["observed_at"], period, dataset)
    ]


def _component_average(customers: list[dict[str, Any]], period: str, key: str) -> float | None:
    values = [
        customer["indicators"][index][key]
        for customer in customers
        for index in range(6 - int(period[0]), 6)
        if customer["indicators"][index][key] is not None
    ]
    return round(sum(values) / len(values), 1) if values else None


def _governorate_statistics(
    dataset: Dataset,
    period: str,
    product: Product | None,
    governorate_filter: str | None,
) -> list[RegionStatistics]:
    results = []
    start_index = 6 - int(period[0])
    history_indices = range(start_index, 6)
    for governorate in GOVERNORATES:
        if governorate_filter and governorate.casefold() != governorate_filter.casefold():
            continue
        customers = [
            item
            for item in _filtered_customers(dataset, product, governorate_filter, period)
            if item["governorate"] == governorate
        ]
        customer_scores: dict[str, float | None] = {}
        for customer in customers:
            history_scores = [
                customer["experience_history"][index]["cxi_score"]
                for index in history_indices
                if customer["experience_history"][index]["cxi_score"] is not None
            ]
            customer_scores[customer["customer_id"]] = (
                sum(history_scores) / len(history_scores) if history_scores else None
            )
        scores = [score for score in customer_scores.values() if score is not None]
        classifications = Counter(
            classify_cxi(score) if score is not None else "Unscored"
            for score in customer_scores.values()
        )
        sites = [item for item in dataset.sites if item["governorate"] == governorate]
        selected_site_ids = {item["site_id"] for item in customers}
        sites = [item for item in sites if item["site_id"] in selected_site_ids]
        customer_ids = {item["customer_id"] for item in customers}
        incidents = [
            item
            for item in dataset.incidents
            if item["customer_id"] in customer_ids
            and _is_in_period(item["started_at"], period, dataset)
        ]
        products: dict[str, int] = {product: 0 for product in PRODUCTS}
        for customer in customers:
            products[customer["product"]] += 1
        results.append(
            RegionStatistics(
                governorate=governorate,
                customer_count=len(customers),
                scored_customer_count=len(scores),
                unscored_customer_count=len(customers) - len(scores),
                cxi_average=sum(scores) / len(scores) if scores else None,
                qos_average=_component_average(customers, period, "qos_score"),
                qoe_average=_component_average(customers, period, "qoe_score"),
                complaint_count=sum(
                    _is_in_period(item["created_at"], period, dataset)
                    for customer in customers
                    for item in customer["complaints"]
                ),
                cxi_classifications={
                    classification: classifications.get(classification, 0)
                    for classification in CLASSIFICATIONS
                },
                product_distribution=products,
                high_risk_customer_count=sum(
                    item["churn_prediction"]["high_risk"] for item in customers
                ),
                site_count=len(sites),
                incident_count=len(incidents),
            )
        )
    return results


def create_router(dataset: Dataset, settings: Settings) -> APIRouter:
    router = APIRouter(prefix="/api/v1")
    response_metadata = _metadata(dataset)

    @router.get("/health", response_model=HealthResponse, tags=["system"])
    def health() -> HealthResponse:
        return HealthResponse(status="ok", metadata=response_metadata)

    @router.get("/overview", response_model=OverviewResponse, tags=["overview"])
    def overview(
        period: str = Query(default="6m", pattern="^(1m|3m|6m)$"),
        product: Product | None = None,
        governorate: str | None = None,
    ) -> OverviewResponse:
        if governorate and governorate.casefold() not in {name.casefold() for name in GOVERNORATES}:
            raise HTTPException(status_code=422, detail="Unknown governorate.")
        customers = [
            customer
            for customer in dataset.customers
            if (not product or customer["product"] == product)
            and (not governorate or customer["governorate"].casefold() == governorate.casefold())
        ]
        history_month_count = int(period[0])
        history_start = max(0, 6 - history_month_count)
        history_indices = range(history_start, 6)
        customer_period_scores: dict[str, float | None] = {}
        for customer in customers:
            scores = [
                customer["experience_history"][index]["cxi_score"]
                for index in history_indices
                if customer["experience_history"][index]["cxi_score"] is not None
            ]
            customer_period_scores[customer["customer_id"]] = (
                sum(scores) / len(scores) if scores else None
            )
        cxi_scores = [score for score in customer_period_scores.values() if score is not None]
        qos_scores = [
            customer["indicators"][index]["qos_score"]
            for customer in customers
            for index in history_indices
            if customer["indicators"][index]["qos_score"] is not None
        ]
        qoe_scores = [
            customer["indicators"][index]["qoe_score"]
            for customer in customers
            for index in history_indices
            if customer["indicators"][index]["qoe_score"] is not None
        ]
        cxi_average = sum(cxi_scores) / len(cxi_scores) if cxi_scores else None
        high_risk_count = sum(item["churn_prediction"]["high_risk"] for item in customers)
        classification_counts = Counter(
            classify_cxi(score) if score is not None else "Unscored"
            for score in customer_period_scores.values()
        )
        experience_distribution = [
            ExperienceDistributionEntry(
                classification=classification,
                count=classification_counts.get(classification, 0),
            )
            for classification in CLASSIFICATIONS
        ]

        history_points = []
        for month_index in range(history_start, 6):
            scores = [
                customer["experience_history"][month_index]["cxi_score"]
                for customer in customers
                if customer["experience_history"][month_index]["cxi_score"] is not None
            ]
            qos_history = [
                customer["indicators"][month_index]["qos_score"]
                for customer in customers
                if customer["indicators"][month_index]["qos_score"] is not None
            ]
            qoe_history = [
                customer["indicators"][month_index]["qoe_score"]
                for customer in customers
                if customer["indicators"][month_index]["qoe_score"] is not None
            ]
            observed_at = (
                customers[0]["experience_history"][month_index]["observed_at"]
                if customers
                else response_metadata.observation_period_end
            )
            history_points.append(
                HistoricalEvolutionEntry(
                    month=observed_at.strftime("%Y-%m"),
                    cxi=sum(scores) / len(scores) if scores else None,
                    qos=round(sum(qos_history) / len(qos_history), 1) if qos_history else None,
                    qoe=round(sum(qoe_history) / len(qoe_history), 1) if qoe_history else None,
                )
            )

        factor_counts: Counter[str] = Counter()
        for customer in customers:
            seen_for_customer = {
                item["feature"]
                for item in customer["churn_prediction"]["feature_attributions"]
                if item["direction"] == "increases_risk" and item["contribution"] > 0
            }
            factor_counts.update(seen_for_customer)
        leading_factors = [
            LeadingChurnFactor(factor=factor, customer_count=count)
            for factor, count in sorted(
                factor_counts.items(), key=lambda entry: (-entry[1], entry[0])
            )
        ]

        regional_performance = []
        for region in GOVERNORATES:
            regional_customers = [item for item in customers if item["governorate"] == region]
            if not regional_customers:
                continue
            regional_scores = [
                customer_period_scores[item["customer_id"]]
                for item in regional_customers
                if customer_period_scores[item["customer_id"]] is not None
            ]
            regional_performance.append(
                RegionalPerformance(
                    governorate=region,
                    customer_count=len(regional_customers),
                    cxi=(sum(regional_scores) / len(regional_scores) if regional_scores else None),
                    high_risk_count=sum(
                        item["churn_prediction"]["high_risk"] for item in regional_customers
                    ),
                )
            )

        selected_customers = {item["customer_id"] for item in customers}
        selected_sites = {item["site_id"] for item in customers}
        proposed_action_count = sum(
            1
            for action in dataset.actions
            if (
                action["customer_id"] in selected_customers
                or (action["scope"] == "site" and action["site_id"] in selected_sites)
            )
        )
        return OverviewResponse(
            customer_population=CustomerPopulation(
                total=len(customers),
                evaluated=len(cxi_scores),
            ),
            cxi=CXISummary(
                score=cxi_average,
                classification=classify_cxi(cxi_average) if cxi_average is not None else None,
            ),
            high_risk=HighRiskSummary(
                count=high_risk_count,
                percentage=(round(high_risk_count * 100 / len(customers), 1) if customers else 0.0),
            ),
            averages=ExperienceAverages(
                qos=round(sum(qos_scores) / len(qos_scores), 1) if qos_scores else None,
                qoe=round(sum(qoe_scores) / len(qoe_scores), 1) if qoe_scores else None,
            ),
            experience_distribution=experience_distribution,
            historical_evolution=history_points,
            leading_churn_factors=leading_factors,
            regional_performance=regional_performance,
            proposed_action_count=proposed_action_count,
            metadata=response_metadata,
        )

    @router.get(
        "/customers",
        response_model=PaginatedResponse[Customer],
        tags=["customers"],
    )
    def list_customers(
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=25, ge=1, le=100),
        q: Annotated[str | None, Query(max_length=100)] = None,
        product: Product | None = None,
        governorate: str | None = None,
        cxi_classification: CXIClassification | None = None,
        risk_tier: RiskTier | None = None,
        high_risk: bool | None = None,
        sort_by: str = Query(
            default="customer_id",
            pattern="^(customer_id|product|governorate|cxi_score|churn_probability)$",
        ),
        order: str = Query(default="asc", pattern="^(asc|desc)$"),
    ) -> PaginatedResponse[Customer]:
        if governorate and governorate.casefold() not in {name.casefold() for name in GOVERNORATES}:
            raise HTTPException(status_code=422, detail="Unknown governorate.")
        needle = q.casefold().strip() if q else None
        customers = []
        for customer in dataset.customers:
            experience = customer["experience"]
            churn = customer["churn_prediction"]
            if needle and not any(
                needle in str(customer[key]).casefold()
                for key in ("customer_id", "governorate", "site_id", "product")
            ):
                continue
            if product and customer["product"] != product:
                continue
            if governorate and customer["governorate"].casefold() != governorate.casefold():
                continue
            if cxi_classification and experience["cxi_classification"] != cxi_classification:
                continue
            if risk_tier and churn["risk_tier"] != risk_tier:
                continue
            if high_risk is not None and churn["high_risk"] != high_risk:
                continue
            customers.append(customer)

        sort_key = {
            "customer_id": lambda item: item["customer_id"],
            "product": lambda item: item["product"],
            "governorate": lambda item: item["governorate"],
            "cxi_score": lambda item: item["experience"]["cxi_score"],
            "churn_probability": lambda item: item["churn_prediction"]["probability"],
        }[sort_by]
        populated = [item for item in customers if sort_key(item) is not None]
        missing = [item for item in customers if sort_key(item) is None]
        populated.sort(
            key=lambda item: (sort_key(item), item["customer_id"]),
            reverse=order == "desc",
        )
        missing.sort(key=lambda item: item["customer_id"])
        return PaginatedResponse[Customer](
            **_page(populated + missing, page, page_size, response_metadata)
        )

    @router.get(
        "/customers/{customer_id}",
        response_model=CustomerDetailResponse,
        tags=["customers"],
    )
    def get_customer(customer_id: str) -> CustomerDetailResponse:
        for customer in dataset.customers:
            if customer["customer_id"] == customer_id.upper():
                return CustomerDetailResponse(
                    customer=CustomerDetail(**customer),
                    metadata=response_metadata,
                )
        raise HTTPException(status_code=404, detail="Customer not found.")

    @router.get(
        "/geo/governorates",
        response_model=GovernoratesResponse,
        tags=["geography"],
    )
    def governorates(
        period: str = Query(default="6m", pattern="^(1m|3m|6m)$"),
        product: Product | None = None,
        governorate: str | None = None,
    ) -> GovernoratesResponse:
        if governorate and governorate.casefold() not in {name.casefold() for name in GOVERNORATES}:
            raise HTTPException(status_code=422, detail="Unknown governorate.")
        return GovernoratesResponse(
            items=_governorate_statistics(dataset, period, product, governorate),
            metadata=response_metadata,
        )

    @router.get(
        "/churn/overview",
        response_model=ChurnOverviewResponse,
        tags=["churn"],
    )
    def churn_overview(
        period: str = Query(default="6m", pattern="^(1m|3m|6m)$"),
        product: Product | None = None,
        governorate: str | None = None,
    ) -> ChurnOverviewResponse:
        if governorate and governorate.casefold() not in {name.casefold() for name in GOVERNORATES}:
            raise HTTPException(status_code=422, detail="Unknown governorate.")
        customers = _filtered_customers(dataset, product, governorate, period)
        predictions = [customer["churn_prediction"] for customer in customers]
        tier_counts = Counter(item["risk_tier"] for item in predictions)
        attributions: dict[str, list[float]] = defaultdict(list)
        directions: dict[str, Counter[str]] = defaultdict(Counter)
        for prediction in predictions:
            for attribution in prediction["feature_attributions"]:
                attributions[attribution["feature"]].append(attribution["contribution"])
                directions[attribution["feature"]][attribution["direction"]] += 1
        top_attributions = []
        for feature, values in attributions.items():
            mean_contribution = round(sum(values) / len(values), 3)
            direction = (
                "increases_risk"
                if directions[feature]["increases_risk"] >= directions[feature]["decreases_risk"]
                else "decreases_risk"
            )
            top_attributions.append(
                FeatureAttribution(
                    feature=feature,
                    contribution=mean_contribution,
                    direction=direction,
                )
            )
        top_attributions.sort(key=lambda item: abs(item.contribution), reverse=True)
        high_risk_count = sum(item["high_risk"] for item in predictions)
        return ChurnOverviewResponse(
            total_customers=len(customers),
            high_risk_count=high_risk_count,
            high_risk_share=(round(high_risk_count / len(customers), 4) if customers else 0),
            average_probability=(
                round(sum(item["probability"] for item in predictions) / len(predictions), 3)
                if predictions
                else 0
            ),
            threshold=settings.churn_high_risk_threshold,
            prediction_horizon_days=settings.churn_prediction_horizon_days,
            risk_tier_counts={
                tier: tier_counts.get(tier, 0) for tier in ("high", "moderate", "low")
            },
            top_attributions=top_attributions,
            metadata=response_metadata,
        )

    @router.get(
        "/network/overview",
        response_model=NetworkOverviewResponse,
        tags=["network"],
    )
    def network_overview(
        period: str = Query(default="6m", pattern="^(1m|3m|6m)$"),
        product: Product | None = None,
        governorate: str | None = None,
    ) -> NetworkOverviewResponse:
        if governorate and governorate.casefold() not in {name.casefold() for name in GOVERNORATES}:
            raise HTTPException(status_code=422, detail="Unknown governorate.")
        customers = _filtered_customers(dataset, product, governorate, period)
        customers_by_site: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for customer in customers:
            customers_by_site[customer["site_id"]].append(customer)
        site_ids = set(customers_by_site)
        history_indices = range(6 - int(period[0]), 6)
        selected_customer_ids = {customer["customer_id"] for customer in customers}
        incidents = [
            item
            for item in dataset.incidents
            if item["customer_id"] in selected_customer_ids
            and _is_in_period(item["started_at"], period, dataset)
        ]
        incidents_by_site = Counter(item["site_id"] for item in incidents)
        network_sites = []
        for site in dataset.sites:
            site_customers = customers_by_site.get(site["site_id"])
            if not site_customers:
                continue
            customer_scores = []
            for customer in site_customers:
                monthly_scores = [
                    customer["experience_history"][index]["cxi_score"]
                    for index in history_indices
                    if customer["experience_history"][index]["cxi_score"] is not None
                ]
                if monthly_scores:
                    customer_scores.append(sum(monthly_scores) / len(monthly_scores))
            cxi_average = sum(customer_scores) / len(customer_scores) if customer_scores else None
            site_customer_count = len(site_customers)
            cells = [dict(cell) for cell in site["cells"]]
            for cell_index, cell in enumerate(cells):
                cell["customer_count"] = site_customer_count // 2 + (
                    1 if cell_index < site_customer_count % 2 else 0
                )
            network_sites.append(
                NetworkSite(
                    **{
                        **site,
                        "customer_count": site_customer_count,
                        "cxi_average": cxi_average,
                        "incident_count": incidents_by_site[site["site_id"]],
                        "cells": cells,
                        "qos_average": _component_average(site_customers, period, "qos_score"),
                        "qoe_average": _component_average(site_customers, period, "qoe_score"),
                    }
                )
            )
        network_links = [
            link
            for link in dataset.network_links
            if link["source_site_id"] in site_ids and link["target_site_id"] in site_ids
        ]
        return NetworkOverviewResponse(
            sites=network_sites,
            links=network_links,
            total_sites=len(network_sites),
            total_cells=sum(len(site.cells) for site in network_sites),
            total_incidents=len(incidents),
            metadata=response_metadata,
        )

    @router.get(
        "/actions",
        response_model=PaginatedResponse[RecommendedAction],
        tags=["actions"],
    )
    def actions(
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=25, ge=1, le=100),
        period: str = Query(default="6m", pattern="^(1m|3m|6m)$"),
        q: Annotated[str | None, Query(max_length=100)] = None,
        governorate: str | None = None,
        product: Product | None = None,
        scope: ActionScope | None = None,
        priority: ActionPriority | None = None,
    ) -> PaginatedResponse[RecommendedAction]:
        if governorate and governorate.casefold() not in {name.casefold() for name in GOVERNORATES}:
            raise HTTPException(status_code=422, detail="Unknown governorate.")
        selected_customers = _filtered_customers(dataset, product, governorate, period)
        selected_customer_ids = {item["customer_id"] for item in selected_customers}
        selected_site_ids = {item["site_id"] for item in selected_customers}
        needle = q.casefold().strip() if q else None
        filtered = [
            action
            for action in dataset.actions
            if _is_in_period(action["generated_at"], period, dataset)
            and (
                action["customer_id"] in selected_customer_ids
                or (action["scope"] == "site" and action["site_id"] in selected_site_ids)
            )
            and (not scope or action["scope"] == scope)
            and (not priority or action["priority"] == priority)
            and (
                not needle
                or needle in action["title"].casefold()
                or needle in action["rationale"].casefold()
                or needle in str(action["customer_id"]).casefold()
                or needle in str(action["site_id"]).casefold()
            )
        ]
        priority_order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
        filtered.sort(key=lambda item: (priority_order[item["priority"]], item["action_id"]))
        values = _page(filtered, page, page_size, response_metadata)
        return PaginatedResponse[RecommendedAction](**values)

    @router.get(
        "/complaints/overview", response_model=ComplaintOverviewResponse, tags=["complaints"]
    )
    def complaint_overview(
        period: str = Query(default="6m", pattern="^(1m|3m|6m)$"),
        product: Product | None = None,
        governorate: str | None = None,
    ) -> ComplaintOverviewResponse:
        if governorate and governorate.casefold() not in {name.casefold() for name in GOVERNORATES}:
            raise HTTPException(status_code=422, detail="Unknown governorate.")
        customers = _filtered_customers(dataset, product, governorate, period)
        complaints = [
            item
            for customer in customers
            for item in customer["complaints"]
            if _is_in_period(item["created_at"], period, dataset)
        ]
        customer_categories = Counter(
            (item["customer_id"], item["category"]) for item in complaints
        )
        return ComplaintOverviewResponse(
            total_complaints=len(complaints),
            affected_customers=len({item["customer_id"] for item in complaints}),
            recurring_customers=len(
                {customer for (customer, _), count in customer_categories.items() if count > 1}
            ),
            categories=dict(Counter(item["category"] for item in complaints)),
            statuses=dict(Counter(item["status"] for item in complaints)),
            items=sorted(complaints, key=lambda item: item["created_at"], reverse=True),
            metadata=response_metadata,
        )

    @router.get(
        "/models/health",
        response_model=ModelHealthResponse,
        tags=["models"],
    )
    def models_health() -> ModelHealthResponse:
        return ModelHealthResponse(
            status="healthy",
            mode="synthetic_rules",
            experience_scoring_model="Weighted CXI v1 (0.4 behavior + 0.2 QoS + 0.4 QoE)",
            churn_prediction_model="Synthetic heuristic v1; not trained or production validated",
            churn_horizon_days=settings.churn_prediction_horizon_days,
            high_risk_threshold=settings.churn_high_risk_threshold,
            last_evaluation=response_metadata.evaluation_timestamp,
            metadata=response_metadata,
        )

    logger.info(
        "Synthetic provider ready: customers=%d sites=%d incidents=%d seed=%d",
        len(dataset.customers),
        len(dataset.sites),
        len(dataset.incidents),
        settings.synthetic_seed,
    )
    return router
