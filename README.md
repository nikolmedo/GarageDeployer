# GarageDeployer

Self-hosted vibe-coding platform: describe an app in natural language, and GarageDeployer
generates the code (via an LLM), builds a Docker image with a smart per-framework
Dockerfile, provisions its databases, and deploys it — all from a web dashboard on your
own single-node box (a home server, a Raspberry Pi, a spare laptop).

**Status:** all 8 phases complete (domain → persistence → Docker/Terraform adapters →
LLM code generation → build pipeline → deployment/DB provisioning/secrets → REST API →
Next.js dashboard → production hardening).

## Architecture

Hexagonal (Ports & Adapters) + Clean Architecture:

- `domain/` — pure business models, ports (ABCs), and services. Imports NOTHING from
  infrastructure, the API, Docker, Terraform, or FastAPI.
- `application/use_cases/` — orchestrate the domain through ports only.
- `infrastructure/` — concrete adapters: `docker/`, `database/`, `llm/`, `build/`,
  `persistence/`, `secrets/`, `backup/`, `terraform/`.
- `api/` — FastAPI adapter: routes, DI wiring, app factory, auth, exception mapping.
- `frontend/` — Next.js dashboard, talks only to the public REST API + two WebSockets.

The full layer map and the governing "domain imports nothing" rule live in
[CLAUDE.md](./CLAUDE.md).

## Quick start

### One-command install (Debian/Ubuntu/Raspberry Pi OS)

```bash
curl -fsSL <install-script-url> | bash -s -- https://github.com/<owner>/<repo>.git
```

The installer clones the repo, installs Docker if missing, generates a `.env` from
`.env.example` (with a random `GARAGEDEPLOYER_SECRET_KEY`), and runs `docker compose up -d`.
It leaves `GARAGEDEPLOYER_API_KEY` blank, so **auth is disabled by default** — set it in
`.env` to require an API key. If you already have the repo checked out, run `./install.sh`
from inside it (no URL argument needed).

Once up, open <http://localhost/>.

### Manual / local dev

```bash
uv sync
uv run pytest tests/ -v            # backend test suite
uv run garagedeployer serve        # or: uv run uvicorn garagedeployer.api.main:app --reload
cd frontend && npm install && npm run dev   # dashboard on http://localhost:3000
```

## Authentication

Auth is OFF by default (a true no-op — the API behaves exactly as it did pre-hardening).
Enable it by setting `GARAGEDEPLOYER_API_KEY` (Bearer token) and/or
`GARAGEDEPLOYER_BASIC_AUTH_USERNAME` + `GARAGEDEPLOYER_BASIC_AUTH_PASSWORD` (HTTP Basic):

- HTTP routes accept `Authorization: Bearer <key>` or HTTP Basic.
- WebSocket routes (build logs, deployment status) accept the API key as a
  `?api_key=<key>` query parameter — browsers can't set Authorization headers on
  `new WebSocket(url)`.
- `/health` and `/api/v1/system/health` are always public.
- The dashboard's `/login` page stores the key in `localStorage` and attaches it to
  requests. This is a convenience layer, **not** a real session boundary.

**Never log secrets.** Passwords, connection strings, `secret_key`, and `api_key` are
never passed to a logger; a static check in `tests/test_smoke.py` enforces this.

## CLI reference

`garagedeployer <command>` (installed as a console script; or `uv run garagedeployer …`).
The CLI talks to the domain/application layer directly, not over HTTP.

| Command | Description |
|---|---|
| `serve` | Run the API server (`--host`, `--port`, `--reload`). |
| `list` | List all projects. |
| `create <name>` | Create a new project. |
| `logs <project_id> [--service NAME]` | Show Docker logs for a project's containers. |
| `system` | Show Docker images, containers, and disk usage. |
| `backup [--output-dir DIR]` | Create a tar.gz backup of the database + secrets file. |
| `restore <archive>` | Restore from a backup (refuses to run while the server is up). |

## Backup & restore

`backup`/`restore` archive **only** the SQLite database and the Fernet-encrypted secrets
file. They deliberately **exclude**:

- `builds_dir` — a regenerable build-context cache (generated source round-trips via
  `Generation.result_code` in SQLite).
- `databases_dir` — live provisioned-database data directories; copying a running
  engine's files without its own dump tool isn't safe/consistent.

## Configuration reference

All settings use the `GARAGEDEPLOYER_` env-var prefix and can be set in `.env`
(see `.env.example`).

| Env var | Type | Default | Description |
|---|---|---|---|
| `GARAGEDEPLOYER_APP_NAME` | str | `GarageDeployer` | Display name. |
| `GARAGEDEPLOYER_DEBUG` | bool | `false` | Debug flag. |
| `GARAGEDEPLOYER_HOST` | str | `0.0.0.0` | Bind host. |
| `GARAGEDEPLOYER_PORT` | int | `8000` | Bind port. |
| `GARAGEDEPLOYER_DATA_DIR` | path | `data` | Root data directory (also used for disk-usage checks). |
| `GARAGEDEPLOYER_DATABASE_URL` | str | `sqlite+aiosqlite:///./data/garagedeployer.db` | Async SQLAlchemy URL. |
| `GARAGEDEPLOYER_SECRET_KEY` | str? | _(none)_ | Master key; required for secret manager / DB provisioning. |
| `GARAGEDEPLOYER_API_KEY` | str? | _(none)_ | Bearer API key; enables auth when set. |
| `GARAGEDEPLOYER_BASIC_AUTH_USERNAME` | str? | _(none)_ | HTTP Basic username; enables auth when set. |
| `GARAGEDEPLOYER_BASIC_AUTH_PASSWORD` | str? | _(none)_ | HTTP Basic password. |
| `GARAGEDEPLOYER_ANTHROPIC_API_KEY` | str? | _(none)_ | Anthropic API key for code generation. |
| `GARAGEDEPLOYER_LLM_PROVIDER` | str | `anthropic` | Primary LLM provider. |
| `GARAGEDEPLOYER_LLM_MODEL` | str | `claude-opus-4-8` | Anthropic model id. |
| `GARAGEDEPLOYER_LLM_MAX_RETRIES` | int | `3` | LLM call retries. |
| `GARAGEDEPLOYER_LLM_RETRY_BASE_DELAY_SECONDS` | float | `1.0` | Retry backoff base. |
| `GARAGEDEPLOYER_LLM_MAX_OUTPUT_TOKENS` | int | `8192` | Max output tokens per generation. |
| `GARAGEDEPLOYER_OPENAI_COMPAT_BASE_URL` | str? | _(none)_ | Optional OpenAI-compatible endpoint. |
| `GARAGEDEPLOYER_OPENAI_COMPAT_API_KEY` | str? | _(none)_ | OpenAI-compatible API key. |
| `GARAGEDEPLOYER_OPENAI_COMPAT_MODEL` | str? | _(none)_ | OpenAI-compatible model id. |
| `GARAGEDEPLOYER_DOCKER_NETWORK_PREFIX` | str | `gd-net` | Per-project network name prefix. |
| `GARAGEDEPLOYER_REGISTRY_HOST` | str | `localhost` | Local Docker registry host. |
| `GARAGEDEPLOYER_REGISTRY_PORT` | int | `5000` | Local Docker registry port. |
| `GARAGEDEPLOYER_CONTAINER_MEMORY_LIMIT` | str | `512m` | Per-container memory limit (`mem_limit`). |
| `GARAGEDEPLOYER_CONTAINER_CPU_LIMIT` | float | `1.0` | Per-container CPU limit (→ `nano_cpus`). |
| `GARAGEDEPLOYER_DISK_WARNING_THRESHOLD_PERCENT` | float | `90.0` | Disk-usage warning threshold in `/system/health`. |
| `GARAGEDEPLOYER_BUILD_TIMEOUT_SECONDS` | float | `600.0` | Bounded-wait build timeout. |
| `GARAGEDEPLOYER_GENERATION_TIMEOUT_SECONDS` | float | `300.0` | LLM generation timeout (→ HTTP 504). |
| `GARAGEDEPLOYER_DB_HEALTH_CHECK_TIMEOUT_SECONDS` | float | `1.0` | Delay between DB health-check polls. |
| `GARAGEDEPLOYER_DB_HEALTH_CHECK_RETRIES` | int | `10` | DB health-check retry count. |
| `GARAGEDEPLOYER_BUILDS_DIR` | path | `data/builds` | Build-context cache directory. |
| `GARAGEDEPLOYER_DATABASES_DIR` | path | `data/databases` | Provisioned-DB data directory. |
| `GARAGEDEPLOYER_SECRETS_FILE` | path | `data/secrets.enc.json` | Encrypted secrets store. |
| `GARAGEDEPLOYER_BACKUPS_DIR` | path | `data/backups` | Default backup output directory. |
| `GARAGEDEPLOYER_CORS_ALLOWED_ORIGINS` | JSON list | `["*"]` | Allowed CORS origins. |
| `GARAGEDEPLOYER_TERRAFORM_DIR` | path | `data/terraform` | **Reserved/unused** (see limitations). |
| `GARAGEDEPLOYER_CDKTF_EXECUTABLE` | str | `cdktf` | **Reserved/unused** (see limitations). |
| `GARAGEDEPLOYER_GENERATED_PROJECTS_DIR` | path | `data/projects` | **Reserved/unused** (see limitations). |

## Multi-arch / Raspberry Pi

`scripts/build-multiarch.sh` documents the `docker buildx` command to build amd64 + arm64
images (it does not push anywhere by default). Both base images used by the project —
`python:3.12-slim` (backend) and `node:20-slim` (frontend) — have official arm64 variants,
so the images build for a Raspberry Pi.

## Known limitations

- **`DELETE /databases/{id}` always returns 501** — the `DatabaseProvisioner` port has no
  deprovision method (Phase 5).
- **No cascade cleanup on project delete** — deleting a project removes its rows but does
  not tear down its Docker containers, networks, or provisioned databases.
- **No backend list endpoints** for generations/builds/deployments — the dashboard tracks
  those via browser `localStorage`.
- **`cors_allowed_origins` defaults to `["*"]`** — lock this down for any exposed deployment.
- **Terraform/CDKTF adapter is dead code** from Phase 2: it is never constructed by the DI
  layer, and `terraform_dir` / `cdktf_executable` / `generated_projects_dir` are unused.
- **Build timeout is a bounded wait, not true cancellation** — on timeout the OS thread
  running docker-py's blocking build may keep running in the background; the returned Build
  is marked FAILED regardless.
- **Frontend auth is a `localStorage` convenience layer**, not a real session boundary
  (no route guarding, cookies, or logout).
- **WebSocket auth requires an API key** — if only Basic auth is configured (no `api_key`),
  WebSocket connections are always rejected.
