# Inference API

FastAPI is the application gateway. Clients must not call Triton directly.
The existing API conventions are preserved:

| Route | Purpose |
| --- | --- |
| `GET /api/v1/health` | Backend liveness |
| `GET /api/v1/models/tasks` | Task readiness, provenance, model versions |
| `GET /api/v1/models/tasks/{task_id}/manifest` | Loaded manifest |
| `POST /api/v1/inference/integration-test` | Clearly labelled synthetic infrastructure test |
| `POST /api/v1/inference/churn/online` | Churn provider inference |
| `POST /api/v1/contacts/classify` | Contact typology provider inference |
| `POST /api/v1/qoe/score` | Existing provisional QoE formula |

Integration-test request: `{"values":[1,2,3,4]}`. Response includes `input`,
`output`, `is_test_model: true`, provider/source metadata and model version.
The synthetic fixture reports `source: synthetic` and `provider: triton`.
It never counts as a real competition model; the task's `real_model_loaded`
field stays false.

Until Triton is enabled and qualified, the integration endpoint returns 503.
Real task defaults remain the existing synthetic providers; enabling Triton
alone does not activate competition models.

Error envelope: `{"error":{"code":"...","message":"..."}}`.
Validation errors map to 422, unavailable/not-ready to 503, inference timeout
to 504, and invalid model output/inference failure to 502. Production access
control requires the configured API token; never embed it in documentation.

The HTTP client uses configurable connection and request timeouts through
`TRITON_CONNECT_TIMEOUT_SECONDS` and `TRITON_TIMEOUT_SECONDS`. Set
`TRITON_ENABLED=true`, an internal `TRITON_URL`, `MODEL_REPOSITORY_PATH` and
`INTEGRATION_TEST_MANIFEST` only after independent Triton qualification.
Twenty-seven ML and API tests passed on EC2, including custom tensor names,
invalid input, unavailability, timeout propagation and batch behavior. Live FastAPI-to-FIL qualification remains
pending compilation.
