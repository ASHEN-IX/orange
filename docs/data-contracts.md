# Data contracts

All API responses use schema version `1.0.0`. Synthetic records and derived values carry a synthetic provenance marker and must never be presented as production measurements. Dates are ISO-8601 timestamps or dates as appropriate. Unavailable analytical values are `null`, not fabricated defaults.

## Common metadata

`ResponseMetadata` identifies `schema_version`, `data_mode`, `provenance`, `evaluation_timestamp`, `observation_period_start`, `observation_period_end`, `model_version`, and `synthetic_seed`. Synthetic responses use `data_mode: "synthetic"` and provenance that clearly describes deterministic generated data. Record-specific observations expose their observation date where applicable.

`PaginatedResponse[T]` contains `items`, `page`, `page_size`, `total`, `total_pages`, and response metadata. Page and page size are validated by the API; invalid query inputs return a client error.

## Customer

A `Customer` uses a pseudonymous customer identifier, a product (`Mobile` or `Maxbox`), governorate, synthetic site reference, customer experience, churn prediction, and observation timestamp. It contains no customer names, telephone numbers, addresses, or other personal information. Customer collections support pagination, text search over safe synthetic fields, product/governorate/risk filters, and an allowlisted sort field/direction.

## Customer experience

`CustomerExperience` contains nullable normalized `behavior_score`, `qos_score`, and `qoe_score` values in `[0, 100]`, plus nullable `cxi_score`, `cxi_classification`, and `score_status`. CXI is calculated as `0.4 * behavior + 0.2 * QoS + 0.4 * QoE`. It is evaluated only when all three component scores are present and validated. Missing components yield `cxi_score: null`, `cxi_classification: "Unscored"`, and `score_status: "unscored"`. Classification boundaries are Very good `[90,100]`, Satisfactory `[80,90)`, Degraded `[65,80)`, Severely degraded `[50,65)`, and Critical `[0,50)`. This is an operational synthetic index, not subjective customer satisfaction.

## Churn prediction and attribution

`ChurnPrediction` keeps `probability` separate from CXI and includes a risk tier, high-risk flag, horizon, and synthetic feature attributions. Churn horizon and threshold are exposed through response metadata/model health and are provisional settings, not validated operating policy.

`FeatureAttribution` identifies a synthetic feature, its contribution direction/value, optional display label, and model version. Attributions are illustrative and do not establish causal relationships.

## Geography and network

`RegionStatistics` is aggregated from the same customer records as national statistics and includes governorate, customer/evaluated counts, CXI classification counts, product distribution, high-risk count, site count, and incident count.

`NetworkSite` identifies synthetic site/cell records and their governorate, status, customer count, CXI aggregate, and incident count. Synthetic incidents link to affected sites and customers and apply QoS/QoE degradation to linked observations.

## Recommended actions

`RecommendedAction` includes an identifier, rule-based scope, rationale, optional affected customer/region/site/product, priority, expected CXI impact, status, generated timestamp, and model version. These are proposals for analyst review and are not automatically executed.

## Error behavior

Unknown customer identifiers return HTTP 404. Invalid filters, pagination, sorting keys, and values are rejected with a consistent structured error response. Missing/unavailable analytics use `null` and an explicit unevaluated state rather than a success-shaped fallback.


## Phase 2 additive contracts

Existing routes, fields, schema version, deterministic fixtures and CX calculations are preserved.

- `RegionStatistics` adds nullable `qos_average`, nullable `qoe_average`, and integer `complaint_count`. Component means use the selected period, exclude missing values and remain null without observations. Complaint counts include events since the selected period cutoff.
- `NetworkSite` adds nullable period-based `qos_average` and `qoe_average`, using the same component aggregation as the overview.
- `GET /api/v1/complaints/overview` accepts `period=1m|3m|6m` (default 6m), optional `product=Mobile|Maxbox` and valid `governorate`. It returns `total_complaints`, `affected_customers`, `recurring_customers`, category/status count dictionaries, newest-first `items: Complaint[]`, and standard metadata. Recurrence counts distinct customers with more than one event in the same category within the period. Invalid filters return 422. This fixture-sized endpoint returns events without server pagination; the UI paginates them locally.

The period cutoff is the fixture observation end minus 30, 90 or 180 days, inclusive. Customer listing/detail and churn predictions retain Phase 1 latest-snapshot semantics. The frontend explicitly states this distinction. Global product/region apply to aggregate screens; a dedicated customer profile remains tied to its ID. Geographic local selection overrides global region only for its labelled population drill-down. Product comparison intentionally shows both products within the selected region/period.

No mutation endpoints were added. Confirmed action creation/status changes live only in frontend memory until reload. Responsible-team labels are explicitly demo assignments, not fields supplied by the API.
