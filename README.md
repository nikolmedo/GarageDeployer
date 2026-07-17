<!-- markdownlint-disable MD033 MD041 -->
<div align="center">

# 🚗 GarageDeployer

**Your self-hosted vibe-coding platform.**
Describe an app in plain English → get generated code, a Docker image, provisioned databases, and a running deployment — all from a web dashboard on hardware you already own.

[![Release](https://github.com/nikolmedo/GarageDeployer/actions/workflows/release.yml/badge.svg)](https://github.com/nikolmedo/GarageDeployer/actions/workflows/release.yml)
[![Latest release](https://img.shields.io/github/v/release/nikolmedo/GarageDeployer?sort=semver)](https://github.com/nikolmedo/GarageDeployer/releases/latest)
![Python](https://img.shields.io/badge/python-3.12%2B-blue)
![FastAPI](https://img.shields.io/badge/API-FastAPI-009688)
![Next.js](https://img.shields.io/badge/dashboard-Next.js%2015-black)

*Runs on a home server, a Raspberry Pi, or that spare laptop in your garage.*

</div>

---

## Why GarageDeployer?

Cloud "prompt-to-app" platforms are amazing — until you want to own the result. GarageDeployer brings the whole loop home:

- 🗣️ **Prompt → app.** Describe what you want; an LLM (Anthropic or any OpenAI-compatible endpoint) generates the project code.
- 🐳 **Smart builds.** A per-framework Dockerfile generator turns generated code into images automatically — no hand-written Dockerfiles.
- 🗄️ **Databases included.** Postgres, MySQL, Redis, MongoDB, or SQLite provisioned per project, with connection secrets injected automatically.
- 🔐 **Secrets done right.** Credentials are Fernet-encrypted at rest; a static test guards that no secret ever reaches a log line.
- 📊 **One dashboard.** Create, generate, build, deploy, watch live build logs and deployment status over WebSockets — from a Next.js UI.
- 🏠 **Truly self-hosted.** SQLite state, file-based backups, single-node Docker. No Kubernetes, no cloud account, no telemetry.
- 🔔 **Update-aware.** Built-in update checker polls GitHub releases, so your install tells you when a new version ships.

## How it works

```mermaid
flowchart LR
    A["📝 Prompt"] --> B["🤖 LLM code generation"]
    B --> C["🐳 Dockerfile + image build"]
    C --> D["🗄️ Database provisioning"]
    D --> E["🚀 Deployment"]
    E --> F["📊 Dashboard: logs + status"]
```

Everything is orchestrated by a clean hexagonal core — see [Architecture](#architecture).

## Quick start

### One-command install (Debian/Ubuntu/Raspberry Pi OS)

```bash
curl -fsSL https://raw.githubusercontent.com/nikolmedo/GarageDeployer/main/install.sh | bash -s -- https://github.com/nikolmedo/GarageDeployer.git
```

The installer clones the repo, installs Docker if missing, generates a `.env` from
`.env.example` (with a random `GARAGEDEPLOYER_SECRET_KEY`), and runs `docker compose up -d`.
Then open <http://localhost/>.

Auth is **disabled by default** (blank `GARAGEDEPLOYER_API_KEY`) — set it in `.env` to
require an API key. Already have the repo checked out? Just run `./install.sh` from inside it.

### Manual / local dev

```bash
uv sync
uv run pytest tests/ -v            # backend test suite
uv run garagedeployer serve        # or: uv run uvicorn garagedeployer.api.main:app --reload
cd frontend && npm install && npm run dev   # dashboard on http://localhost:3000
```

## Staying up to date

GarageDeployer checks its own GitHub releases:

```bash
$ garagedeployer update-check
Update available: 0.1.0 -> 0.2.0
Release notes: https://github.com/nikolmedo/GarageDeployer/releases/tag/v0.2.0
```

- **CLI:** `garagedeployer update-check`
- **API:** `GET /api/v1/system/update` returns `current_version`, `latest_version`, `update_available`, and release notes.
- **Releases are automated:** merging a version bump (`pyproject.toml`) to `main` runs the test suite and publishes a tagged GitHub release via [`release.yml`](.github/workflows/release.yml).

To upgrade an install: `git pull && docker compose up -d --build`.

## Architecture

Hexagonal (Ports & Adapters) + Clean Architecture. The domain core imports **nothing**
from infrastructure, Docker, or FastAPI — adapters depend on the domain, never
the reverse.

```mermaid
flowchart TB
    subgraph Adapters
        API["api/ — FastAPI routes + DI"]
        FE["frontend/ — Next.js dashboard"]
        INFRA["infrastructure/ — docker, llm, persistence, secrets, backup, database, build"]
    end
    APP["application/use_cases/ — orchestration via ports"]
    DOM["domain/ — pure models, ports (ABCs), services"]

    FE -->|REST + WebSockets| API
    API --> APP
    INFRA --> APP
    APP --> DOM
```

| Layer | Contents |
| --- | --- |
| `domain/` | Pure business models, ports (ABCs), domain services. Zero I/O, zero framework imports. |
| `application/use_cases/` | Orchestrate the domain through ports only. |
| `infrastructure/` | Concrete adapters: `docker/`, `database/`, `llm/`, `build/`, `persistence/`, `secrets/`, `backup/`, `updates/`. |
| `api/` | FastAPI adapter: routes, DI wiring, app factory, auth, exception mapping. |
| `frontend/` | Next.js dashboard — talks only to the public REST API + two WebSockets. |

**Tech stack:** Python 3.12+ · FastAPI · docker-py · SQLAlchemy + SQLite (async) · Anthropic API · uv · pytest · Next.js 15 · Tailwind v4 · shadcn/ui.

## CLI reference

`garagedeployer <command>` (installed as a console script; or `uv run garagedeployer …`).
The CLI talks to the domain/application layer directly, not over HTTP.

| Command | Description |
| --- | --- |
| `serve` | Run the API server (`--host`, `--port`, `--reload`). |
| `list` | List all projects. |
| `create <name>` | Create a new project. |
| `logs <project_id> [--service NAME]` | Show Docker logs for a project's containers. |
| `system` | Show Docker images, containers, and disk usage. |
| `update-check` | Check GitHub releases for a newer version. |
| `backup [--output-dir DIR]` | Create a tar.gz backup of the database + secrets file. |
| `restore <archive>` | Restore from a backup (refuses to run while the server is up). |

## Authentication

Auth is OFF by default (a true no-op — the API behaves as fully unauthenticated).
Enable it by setting `GARAGEDEPLOYER_API_KEY` (Bearer token) and/or
`GARAGEDEPLOYER_BASIC_AUTH_USERNAME` + `GARAGEDEPLOYER_BASIC_AUTH_PASSWORD` (HTTP Basic):

- HTTP routes accept `Authorization: Bearer <key>` or HTTP Basic.
- WebSocket routes (build logs, deployment status) accept the API key as a
  `?api_key=<key>` query parameter — browsers can't set Authorization headers on
  `new WebSocket(url)`. Non-browser clients may instead send an `Authorization`
  header (Bearer or Basic) on the WS handshake.
- `/health` and `/api/v1/system/health` are always public.
- The dashboard's `/login` page stores the key in `localStorage` and attaches it to
  requests. This is a convenience layer, **not** a real session boundary.

**Never log secrets.** Passwords, connection strings, `secret_key`, and `api_key` are
never passed to a logger; a static check in `tests/test_smoke.py` enforces this.

## Backup & restore

`backup`/`restore` archive **only** the SQLite database and the Fernet-encrypted secrets
file. They deliberately **exclude**:

- `builds_dir` — a regenerable build-context cache (generated source round-trips via
  `Generation.result_code` in SQLite).
- `databases_dir` — live provisioned-database data directories; copying a running
  engine's files without its own dump tool isn't safe/consistent.

## Configuration reference

All settings use the `GARAGEDEPLOYER_` env-var prefix and can be set in `.env`
(see [`.env.example`](.env.example)).

| Env var | Type | Default | Description |
| --- | --- | --- | --- |
| `GARAGEDEPLOYER_APP_NAME` | str | `GarageDeployer` | Display name. |
| `GARAGEDEPLOYER_DEBUG` | bool | `false` | Debug flag. |
| `GARAGEDEPLOYER_HOST` | str | `0.0.0.0` | Bind host. |
| `GARAGEDEPLOYER_PORT` | int | `8000` | Bind port. |
| `GARAGEDEPLOYER_DATA_DIR` | path | `data` | Root data directory (also used for disk-usage checks). |
| `GARAGEDEPLOYER_DATABASE_URL` | str | `sqlite+aiosqlite:///./data/garagedeployer.db` | Async SQLAlchemy URL. |
| `GARAGEDEPLOYER_SECRET_KEY` | str? | *(none)* | Master key; required for secret manager / DB provisioning. |
| `GARAGEDEPLOYER_API_KEY` | str? | *(none)* | Bearer API key; enables auth when set. |
| `GARAGEDEPLOYER_BASIC_AUTH_USERNAME` | str? | *(none)* | HTTP Basic username; enables auth when set. |
| `GARAGEDEPLOYER_BASIC_AUTH_PASSWORD` | str? | *(none)* | HTTP Basic password. |
| `GARAGEDEPLOYER_ANTHROPIC_API_KEY` | str? | *(none)* | Anthropic API key for code generation. |
| `GARAGEDEPLOYER_LLM_PROVIDER` | str | `anthropic` | Primary LLM provider. |
| `GARAGEDEPLOYER_LLM_MODEL` | str | `claude-opus-4-8` | Anthropic model id. |
| `GARAGEDEPLOYER_LLM_MAX_RETRIES` | int | `3` | LLM call retries. |
| `GARAGEDEPLOYER_LLM_RETRY_BASE_DELAY_SECONDS` | float | `1.0` | Retry backoff base. |
| `GARAGEDEPLOYER_LLM_MAX_OUTPUT_TOKENS` | int | `8192` | Max output tokens per generation. |
| `GARAGEDEPLOYER_OPENAI_COMPAT_BASE_URL` | str? | *(none)* | Optional OpenAI-compatible endpoint. |
| `GARAGEDEPLOYER_OPENAI_COMPAT_API_KEY` | str? | *(none)* | OpenAI-compatible API key. |
| `GARAGEDEPLOYER_OPENAI_COMPAT_MODEL` | str? | *(none)* | OpenAI-compatible model id. |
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
| `GARAGEDEPLOYER_PROJECTS_DIR` | path | `data/projects` | Persistent per-project workspaces (editable, git-backed working trees). |
| `GARAGEDEPLOYER_SECRETS_FILE` | path | `data/secrets.enc.json` | Encrypted secrets store. |
| `GARAGEDEPLOYER_BACKUPS_DIR` | path | `data/backups` | Default backup output directory. |
| `GARAGEDEPLOYER_GITHUB_REPO` | str | `nikolmedo/GarageDeployer` | GitHub repo polled for release updates. |
| `GARAGEDEPLOYER_UPDATE_CHECK_TIMEOUT_SECONDS` | float | `5.0` | Timeout for the GitHub releases request. |
| `GARAGEDEPLOYER_CORS_ALLOWED_ORIGINS` | JSON list | `["http://localhost:3000", "http://localhost"]` | Allowed CORS origins (production dashboard is same-origin behind nginx). |

## Multi-arch / Raspberry Pi

`scripts/build-multiarch.sh` documents the `docker buildx` command to build amd64 + arm64
images (it does not push anywhere by default). Both base images used by the project —
`python:3.12-slim` (backend) and `node:20-slim` (frontend) — have official arm64 variants,
so the images build for a Raspberry Pi.

## Development

```bash
uv sync                                   # install backend deps
uv run pytest tests/ -v                   # backend test suite
uv run ruff check src tests               # lint
uv run mypy src/garagedeployer            # types
cd frontend && npm test && npm run build  # dashboard tests + build gate
```

The layer rules that keep this codebase honest ("domain imports nothing") live in
[CLAUDE.md](./CLAUDE.md).

## Known limitations

Honest list of the current edges — PRs welcome:

- **Build timeout is a bounded wait, not true cancellation** — on timeout the OS thread
  running docker-py's blocking build may keep running in the background; the returned Build
  is marked FAILED regardless.
- **Frontend auth is a `localStorage` convenience layer**, not a real session boundary
  (no route guarding, cookies, or logout).
