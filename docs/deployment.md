# Deployment (single EC2 host, Docker Compose)

Services: **nginx** (only published port), **frontend** (Next.js standalone), **backend** (FastAPI),
**triton** (optional, profile `triton`). Networks: `public` (nginx), `app` (internal, no egress),
`egress` (backend only, for AWS Bedrock). All containers: non-root, `no-new-privileges`, all
capabilities dropped, json-file log rotation (10 MB × 5), restart `unless-stopped`, CPU/memory limits,
healthchecks. Backend/frontend roots are read-only.

## First deployment

1. Install Docker + Compose plugin on the host. Clone the repo; ensure the working tree is committed.
2. `cp .env.production.example .env.production && chmod 600 .env.production`; fill
   `API_ACCESS_TOKEN` (`openssl rand -hex 32`), `CORS_ORIGINS` (the exact URL users open),
   `HTPASSWD_FILE` (`htpasswd -cB /etc/cxpulse/htpasswd analyst`, kept **outside** the repo).
3. `scripts/deploy/preflight.sh` – validates env, secrets length, htpasswd, manifests, disk, compose.
4. `scripts/deploy/deploy.sh` – builds images tagged with the git SHA, starts the stack, runs
   `verify.sh`, and rolls back automatically if verification fails.
5. `VERIFY_USER=analyst VERIFY_PASS=… scripts/deploy/verify.sh` for the authenticated checks.

Customer-level data is protected twice: nginx basic auth at the edge, and the backend rejects
requests lacking `X-Access-Token` (injected by nginx; never sent to the browser). Request bodies are
capped at 256 KB (nginx and backend); proxy timeouts are 30 s.

## Operations

| Task | Command |
| --- | --- |
| Rollback to previous release | `scripts/deploy/rollback.sh` (re-ups the previous tag, no rebuild) |
| Backup actions DB | `scripts/deploy/backup-actions.sh [dir]` (SQLite online backup + sha256) |
| Restore actions DB | `scripts/deploy/restore-actions.sh <backup.sqlite>` (asks to confirm) |
| Enable Triton (CPU) | set `TRITON_ENABLED=true`, `TRITON_LOAD_MODELS=…`, redeploy |
| Enable Triton GPU | add `-f docker-compose.gpu.yml` (NVIDIA container toolkit required) |
| HTTPS | `NGINX_CONF=tls`, `SERVER_NAME=<your domain>`; mount your cert/key – see below |

Persistent data lives in Docker volumes `cxp-state` (actions SQLite) and `cxp-processed`
(features/predictions). `model_repository/` is bind-mounted read-only.

### HTTPS (prepared, not active)

`infrastructure/nginx/tls.conf.template` expects `/etc/nginx/tls/{fullchain,privkey}.pem`, a real
`SERVER_NAME`, and a published 8443 port. No domain or certificate is bundled or invented; add the
cert volume and port mapping to a local compose override when you have them.

### Bedrock Copilot

`COPILOT_MODE=bedrock` needs `BEDROCK_MODEL_ID` and `BEDROCK_REGION`; credentials come from the EC2
IAM instance role (grant `bedrock:InvokeModel` on the chosen model only). **No default model ID is
assumed.** Without it, production start-up refuses `bedrock` and the Copilot runs deterministically;
the UI always shows the mode (`deterministic`, `bedrock`, `deterministic_fallback`).

## Triton

Image pinned by tag **and digest** (`nvcr.io/nvidia/tritonserver:26.09-py3@sha256:3508…1a5`; ~25 GB,
no CPU-only tag exists – it runs on CPU when no GPU is present). Explicit model control loads only
`TRITON_LOAD_MODELS`. HTTP 8000 and Prometheus metrics 8002 are `expose`d on the internal network only.
