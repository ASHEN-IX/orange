# CX PULSE

CX PULSE is a hackathon prototype for customer-experience and churn intelligence at Orange Tunisia. Phase 2 adds a complete analyst frontend to the Phase 1 versioned API over deterministic, explicitly synthetic data. It does not train models or connect to real customer systems.

## Run locally

Prerequisites: Node.js 20+, pnpm, Python 3.12+, and Docker Compose (optional).

1. Copy `.env.example` to `.env` and keep `DATA_MODE=synthetic`.
2. Install frontend dependencies from the workspace root:

   ```sh
   pnpm install
   ```

3. Start the API:

   ```sh
   cd backend
   python -m venv .venv
   . .venv/bin/activate
   pip install -e '.[dev]'
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```

4. In another terminal, start the frontend from the repository root:

   ```sh
   pnpm dev
   ```

5. Open <http://localhost:3000>. API docs are at <http://localhost:8000/docs>; health is at <http://localhost:8000/api/v1/health>.

For containers, from the repository root run `docker compose up --build`; the frontend is on port 3000 and the API on port 8000. The browser uses a same-origin `/api` proxy; `API_INTERNAL_URL` is only used server-side by the frontend.

## Development

- Backend tests: `cd backend && pytest`
- Frontend lint: `pnpm lint`
- Frontend types: `pnpm typecheck`
- Frontend production build: `pnpm build`
- Fixture generation: `backend/.venv/bin/python scripts/generate_fixtures.py`
  (use `--force` to replace the output, or `--output -` to print JSON)
- Docker configuration: `docker compose config`

## Architecture

- The root pnpm workspace includes `frontend/`; install and run frontend scripts from the repository root.
- `frontend/`: Next.js App Router application; pages retrieve analytics from the API.
- `backend/`: FastAPI routes, response contracts, business services, and data-provider boundary.
- `data/fixtures/`: generated synthetic fixtures; `data/processed/`: ignored generated analytical outputs.
- `model_repository/`: reserved for a future, separately integrated Triton model repository.
- `docs/`: architecture and API/data contract documentation.
- `scripts/`: development and deterministic fixture-generation helpers.

The backend is the source of analytical statistics. The mock provider must derive national and regional summaries from the same deterministic customer population. Future Parquet and inference integrations are extension points only; real-data mode must fail explicitly until implemented.

## API

Versioned routes are served under `/api/v1`:

- `GET /health`
- `GET /overview`
- `GET /customers` (pagination, search, filters, sorting)
- `GET /customers/{customer_id}`
- `GET /geo/governorates`
- `GET /churn/overview`
- `GET /network/overview`
- `GET /complaints/overview`
- `GET /actions`
- `GET /models/health`

Interactive OpenAPI documentation is available at `/docs`.

## Limitations

All customers, network events, indicators, experience scores, attributions, and churn predictions in Phase 1 are artificial. The churn horizon and risk cutoff are provisional configuration values, not validated model policy. CXI is a normalized operational index, not measured subjective satisfaction. Raw KPI normalization, real data ingestion, model training/serving, persistence, and AI integrations are out of scope.

## Phase 2 frontend

Eight analyst sections, Customer 360°, and a contextual simulated Copilot share dark/light themes and global filters. MapLibre loads verified, locally bundled boundaries for all 24 governorates. All interventions require confirmation and remain session simulations. See [Phase 2 delivery report](docs/phase2-report.md) for screens, validation, additive API changes, geography provenance, screenshots and limitations.
