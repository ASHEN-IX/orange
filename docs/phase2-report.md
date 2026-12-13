# CX PULSE — Phase 2 delivery report

Delivered December 13, 2026. Recommendation: **GO for the synthetic Phase 2 demonstration**. Phase 3 has not started.

## Screens and workflows

| Screen | Delivered behavior |
| --- | --- |
| National overview `/` | Eight population/CX/risk/quality/complaint/action KPIs, area trends, churn donut, classification and contributing-factor bars, national map, all 24 regional rankings, highest-probability customers. |
| Geo intelligence `/map` | Real local MapLibre polygons, five metric layers, 2D/3D extrusion, hover values, polygon/search/select navigation, zoom/rotation/pitch/reset, regional statistics and customer drill-down. |
| Customer explorer `/customers` | API search, risk/CX segmentation, sorting/direction, product/region filters, pagination, site population filter and profile links. |
| Customer 360° `/customers/[id]` | Pseudonymous identity, component/global CX, synthetic churn factors, commercial availability, monthly network metrics, complaint events, timeline and confirmed proposed actions in six tabs. |
| Churn intelligence `/churn` | Distribution, product comparison, risk segmentation, heuristic signals and high-risk customer exploration. |
| Network & experience `/network` | Site/cell/incident counts, affected populations, quality analysis, site status filtering and serving-site customer drill-down. |
| Complaint intelligence `/complaints` | Category/status charts, volumes, same-category recurrence, affected population, category filter, locally paginated event table and profile links. |
| Action center `/actions` | API recommendations, priorities, customer associations, demo team assignments, search, pagination and confirmed session status changes. Creation also requires confirmation. |
| Model observatory `/models` | Registry, synthetic provenance, local-rule inference, provisional risk policy and explicitly unavailable serving/evaluation capabilities. |
| Global Copilot drawer | Contextual, deterministic responses grounded in API results, customer explanation and network/model summaries; explicitly simulated. |

Dark is the default; light mode is persisted. Compact/expanded desktop navigation and mobile navigation share scope filters. Shared charts, tables, statuses, error/retry, loading, empty, modal and drawer components provide consistent behavior. Focus indicators, modal focus trapping, Escape handling and reduced-motion preferences are supported.

## Architecture and dependencies

Next.js and FastAPI remain the only application services. TanStack Query caches typed API resources with a one-minute freshness window. ECharts and MapLibre load dynamically. Analytical customer fixtures stay server-side; geographic boundaries are fetched as a separate static asset rather than embedded in JavaScript.

Existing React, Next.js, ECharts, MapLibre, TanStack Query and Lucide dependencies were reused. The only added package is development-only `@types/geojson`. No model training, Triton, Bedrock, real contact workflow, infrastructure service or database was introduced.

The requested screenshot reference was not present in the supplied attachments. The supplied design tokens and V3 HTML functional reference guided the implementation.

## Geographic provenance and integrity

The bundled, unchanged simplified WGS84 boundary database comes from [geoBoundaries TUN ADM1](https://github.com/wmgeolab/geoBoundaries/tree/main/releaseData/gbOpen/TUN/ADM1), original source OpenStreetMap / Wambacher. Boundary ID **TUN-ADM1-13205935**, reference year **2017**, upstream build **December 12, 2023**, retrieved **December 13, 2026**. License: **ODbL 1.0**. Attribution, metadata and SHA-256 digest are in `frontend/public/geo/NOTICE.md` and `provenance.json`.

Automated verification checks 24 Polygon/MultiPolygon features, coordinate ranges consistent with Tunisia and an exact one-to-one match to all 24 API governorates. Runtime matching normalizes diacritics/spaces and El Kef → Kef. No administrative geometry was invented. Synthetic site/customer coordinates are not rendered; delegation and site geographic drill-down are explicitly unavailable.

Default map value is `100 × (Severely degraded + Critical) / evaluated customers`, exactly the proportion with CX below 65. Churn is the high-risk population percentage; QoS/QoE show `100 − component mean`; complaints are events per 100 customers. Shared severity bins are `<10`, `10–<20`, `20–<35`, `≥35`, plus gray for unavailable. Empty denominators remain unavailable. Extrusion height follows the selected metric and is explicitly not terrain elevation.

## API contracts and analytical semantics

All Phase 1 routes, fields, schema version, deterministic seed, scoring rules and existing tests remain intact. Additive changes are documented in [data contracts](data-contracts.md):

- Regional records add nullable `qos_average`, nullable `qoe_average`, and `complaint_count`.
- Network site records add nullable period-based `qos_average` and `qoe_average`.
- New `GET /api/v1/complaints/overview` supports period/product/governorate and returns volumes, affected/recurring populations, categories, statuses, complaint records and provenance.

CX remains `0.40 × Behavior + 0.20 × QoS + 0.40 × QoE` with the official five classification intervals. Missing component observations are excluded from component means; incomplete CX remains unscored. No missing analytical value is silently changed into zero.

Aggregate period filters use the existing 30/90/180-day windows. Customer and churn scores retain latest-snapshot semantics, stated in the UI. Profiles always represent their selected ID. Product comparison intentionally shows both products in the selected region/period. Local geographic selection explicitly overrides global region for its population drill-down. API-derived figures are never replaced with independent random values.

## Automated checks

| Check | Result |
| --- | --- |
| Existing backend baseline | 28 passed before implementation |
| Final backend suite | **31 passed**, including complaints reconciliation/validation, regional quality and complaint consistency, empty component means, additive network fields and all 24 geographic mappings |
| Frontend ESLint | Passed |
| TypeScript | Passed |
| Production Next.js build | Passed locally and in the final Docker image; 11 generated pages, including framework pages, plus dynamic customer profile |
| Docker Compose configuration | Passed |
| Docker image builds | Passed for both services |
| Compose startup/health | Both services healthy; frontend :3000, API :8000 |
| Diff whitespace | Passed |

The backend suite emits one existing Starlette TestClient/httpx deprecation warning.

## Real browser verification

The requested `preview_start`, `preview_snapshot`, `preview_console_logs`, `preview_click`, `preview_fill` and `preview_screenshot` tools are not available in this environment, and there is no `.Codex/launch.json`. Verification instead used the real Codex in-app browser against a temporary dev server and then the rebuilt Docker production app. No standalone Playwright browser was launched.

Observed and exercised:

- Every application route, including the dedicated customer profile; all eight production navigation routes loaded their data.
- Global scope changes to Mobile / Sfax / last month remained consistent across map → explorer → profile → actions → churn/network/complaints. Explorer population was 21; profile scope independence was explicit.
- API search, true empty results, two-page population navigation, profile links and all six profile tabs.
- Create-action cancellation and confirmation; status-change cancellation and confirmation; session state retained during navigation.
- Customer-context Copilot returned the selected customer's actual 77.2 CX and 49.8% synthetic risk.
- Complaint category filtering and populated/empty cohorts.
- Network outage filtering and site population drill-down.
- Map national rendering, 2D/3D extrusion, all five layers, selection from polygon and selector, hover tooltip, zoom controls, keyboard pitch/rotation and reset. A polygon click selected Kebili and displayed its 47.6% below-65 value.
- Dark/light modes, expanded/compact desktop navigation and 390 × 844 mobile layout. Mobile map and overview had no document-wide horizontal overflow; the scope strip/table overflow is locally scrollable.
- Loading, empty and API failure states. A temporary API process stopped; the page displayed “Analytics unavailable”. Restarting it and using Retry restored both network and quality data.
- No new browser console errors after the map lifecycle fix, including the final production pass.

Browser testing found and fixed a Strict Mode map-source lifecycle error and initial/reset camera interference. Final browser checks include those fixes.

## Screenshots

JPEG evidence is saved locally under `artifacts/phase2/` (ignored by Git):

- `overview-dark.jpg` — final Docker national overview.
- `map-dark.jpg` — final Docker 3D governorate map.
- `overview-light.jpg` — final Docker light theme.
- `mobile-map.jpg` — responsive 390 × 844 map in the dev preview.

## Remaining limits

All customer analytics are deterministic synthetic demonstrations. The preserved seed has **zero customers above the 70% high-risk cutoff**; high-risk exploration correctly stays empty. Recurring same-category complaints are also zero in this fixture; counts were not invented to fill panels.

Commercial revenue/tenure, verified site/delegation geometry, trained-model evaluation, real inference serving and a live LLM are unavailable. Model Observatory states this explicitly. “Healthy” refers to the local synthetic provider, not Triton or production ML quality.

Actions and responsible-team assignments are labelled simulations. Changes reset on browser reload and never contact customers or modify networks. Action status filtering applies to the current API page and is labelled accordingly. Complaint events use fixture-sized responses and local pagination; a production-scale event feed would need server pagination. The boundary database is a versioned administrative visualization, not a live cadastral source.

## Git delivery

Git was initialized after excluding secrets and generated data. Baseline: `148fddb` (`chore: preserve Phase 1 baseline`). Phase 2 is delivered in the subsequent `feat: complete Phase 2 analyst experience` commit; its exact hash is reported in the chat and available through `git log -1`. Screenshots are retained locally outside the commit. No Phase 3 work was performed.
