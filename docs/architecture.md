# CX PULSE architecture (Phase 1)

## Runtime shape

Phase 1 has two application services: a Next.js web application and a FastAPI service. The browser calls the web application's same-origin `/api` route; the Next.js server forwards that request to the backend using `API_INTERNAL_URL`. Docker Compose exposes only ports 3000 and 8000. The frontend does not use a Docker-internal hostname in browser code.

The backend owns all generated data and analytical aggregation. HTTP routes validate requests and response models, services implement calculations, and a provider interface supplies records. `MockDataProvider` is deterministic and is selected only when `DATA_MODE=synthetic`. Any unsupported real-data mode must fail during startup or at the operation boundary instead of quietly falling back to mock values.

## Backend boundaries

- **Routes:** thin, versioned handlers under `/api/v1`.
- **Schemas:** Pydantic request/response contracts, including metadata and provenance.
- **Services:** CXI scoring, filters, and aggregates.
- **Providers:** mock implementation now; Parquet and inference providers are future extension points.
- **Storage:** the fixture generator writes synthetic JSON on demand; processed data is reserved for later analytical integration. DuckDB/Parquet and SQLite are future integrations and are not required for this synthetic in-memory phase.

## Data flow

The seeded fixture generator creates customers, products, locations, sites/cells, indicators, complaints, incidents, churn estimates, attributions, and rule-based actions with shared identifiers. Customer-to-site and incident-to-site links support coherent affected-customer summaries. National and governorate aggregates are computed over the same customer records, not separately sampled values.

The overview endpoint is the dashboard's single source for overview KPIs and series. Customer exploration and other pages use the corresponding API endpoints. Missing analytical components remain null and produce an unevaluated CXI; no imputation policy is assumed.

## Future extension points

- Replace `MockDataProvider` with a validated Parquet provider without changing frontend contracts.
- Add Triton inference behind a backend inference interface; do not expose model servers to the browser or publish them in Compose.
- Add SQLite only when application persistence is needed.
- Integrate validated source KPI normalization and model-version governance after the data science team supplies approved specifications.

## Operational configuration

Environment variables configure data mode, synthetic seed, provisional churn prediction horizon and high-risk threshold, log level, and allowed development CORS origins. Local credentials and real datasets/model binaries are excluded from version control.
