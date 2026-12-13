# CX Pulse backend

Phase 1 FastAPI service, backed exclusively by locally generated synthetic
records. There is no live ingestion, customer-data source, or real-data
fallback. Customer records use pseudonymous IDs only.

## Run

Requires Python 3.12 or newer.

```sh
python -m venv .venv
. .venv/bin/activate
pip install -e '.[dev]'
uvicorn app.main:app --reload
```

The OpenAPI UI is at `/docs`. Run `pytest` and `ruff check .` from this
directory. The Dockerfile starts the API on port 8000.

## Configuration

Settings use the same unprefixed environment variables as the Compose
configuration:

- `DATA_MODE=synthetic` — the only supported value; other modes fail startup.
- `SYNTHETIC_SEED=20261213` — controls deterministic fixtures.
- `CHURN_PREDICTION_HORIZON_DAYS=90`
- `CHURN_HIGH_RISK_THRESHOLD=0.70`
- `LOG_LEVEL=INFO`
- `CORS_ORIGINS` — comma-separated origins or a JSON string array.

The churn model is a deterministic illustrative heuristic, not a trained or
validated production model. Its horizon and high-risk threshold are provisional
and exposed in the API.

## API

All application endpoints are under `/api/v1`:

- `GET /health`
- `GET /overview`
- `GET /customers` — validated pagination (`page`, `page_size`), `q`, product,
  governorate, CXI classification, risk-tier and high-risk filters, plus sorting.
- `GET /customers/{customer_id}` — experience, churn prediction, six months of
  indicators/history, complaints, and linked incidents.
- `GET /geo/governorates`
- `GET /churn/overview`
- `GET /network/overview`
- `GET /actions` — paginated and filterable recommended actions.
- `GET /models/health`

`/overview` accepts `period=1m|3m|6m` (default `6m`), `product=Mobile|Maxbox`,
and `governorate=<name>`. `/geo/governorates`, `/churn/overview`,
`/network/overview`, and `/actions` accept the same filters. Product and
governorate select the cohort; period selects the monthly observations used for
CXI, evaluation, QoS/QoE averages, distribution, and regional/site CXI. Churn
predictions and actions are current observations, restricted to the selected
cohort and window.

Successful responses include `ResponseMetadata` describing synthetic
provenance, observation period, evaluation timestamp, model/schema versions,
and seed. Errors have the consistent shape `{ "error": { "code", "message",
"details" }, "metadata": ... }`.

The fixture has 1,000 customers across all 24 governorates, both `Mobile` and
`Maxbox` products, 48 synthetic sites with 96 cells, customer/site-linked
complaints and incidents, historical experience indicators, churn factors, and
recommended actions. Regional and national summaries are calculated from the
same underlying records.

`app.data.provider.DataProvider` is the provider interface;
`MockDataProvider(settings).load()` is the synthetic fixture entry point used
by `get_dataset(settings)`. `ParquetDataProvider` and
`TritonInferenceProvider` are explicit, unsupported extension stubs and fail
clearly if called; neither attempts fallback. Application logs are JSON
structured and omit customer-level/request identifiers.

CXI is `0.4 × behavior + 0.2 × QoS + 0.4 × QoE`, only when all three validated
components exist. Missing any component yields null CXI and `Unscored`; no
imputation or weight renormalization occurs. Classification uses the unrounded
formula result: `Very good`
(90+), `Satisfactory` (80–<90), `Degraded` (65–<80), `Severely degraded`
(50–<65), and `Critical` (<50). Churn probability is separate from CXI.
