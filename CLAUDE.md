# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Current State

**All 8 phases are complete and committed.** The repo has a full hexagonal backend
(`src/garagedeployer/` with `domain/`, `application/`, `infrastructure/`, `api/`), a
Next.js dashboard (`frontend/`), a `garagedeployer` CLI, Docker/compose/nginx deployment
files, a one-command `install.sh`, and a passing pytest suite. See `README.md` for the
user-facing overview and the full configuration reference.

Still trust the disk over any description here or in the plan — check what actually
exists before making assumptions.

## What This Project Is

VibeDock: a self-hosted "vibe coding" platform — create apps from natural-language prompts, compile them into Docker images, and deploy them with their associated databases, all from a web dashboard.

**Architecture:** Hexagonal (Ports & Adapters) + Clean Architecture. A pure-Python domain core with zero infrastructure knowledge, wrapped by an application layer (use cases), exposed via a FastAPI REST API, and consumed by a Next.js dashboard.

**Tech stack:** Python 3.12+, FastAPI, docker-py, CDK for Terraform (cdktf), SQLAlchemy + SQLite (async, aiosqlite), Anthropic API, uv (package manager), pytest. Frontend: Next.js 15, Tailwind, shadcn/ui.

**Governing rule:** the domain core must import NOTHING from infrastructure, the API layer, Docker, Terraform, or FastAPI — only pure business models and ports (ABCs/interfaces). Infrastructure adapters depend on the domain, never the reverse.

## Layer Map (target structure)

```
src/domain/          pure business logic — models, ports (ABCs), domain services. No I/O, no framework imports.
src/application/     use cases + DTOs, orchestrate domain + ports.
src/infrastructure/  concrete adapters: docker/, terraform/, llm/, persistence/, build/.
src/api/             FastAPI adapter — routes, DI wiring (Depends()), app factory.
frontend/            Next.js dashboard, consumes the REST API.
terraform/           CDKTF Python app (per-project IaC stacks under data/terraform/{id}/).
```

The exhaustive directory tree (every file under each of the above) is documented in `vibedock-master-plan.md` — treat that as the source of truth rather than duplicating it here.

## How Work Is Organized: Phased Plan

`vibedock-master-plan.md` is the implementation roadmap. Each phase (Fase 0–8) is a **self-contained prompt** meant to be executed by Claude Code in order. Rules:

- **Phases are strictly sequential and gated.** Do not start the next phase until the current phase's specified tests pass.
- Each phase prompt in the plan ends with a prescribed commit message (e.g. `"feat: Phase 0 — project scaffold with hexagonal architecture skeleton"`). Use conventional-commits format as given — no AI attribution in commits (per user's global rule).
- Phase 0 has not been run yet, so first real action in this repo is executing the Phase 0 prompt (scaffold pyproject.toml, directory skeleton, port ABC stubs, domain model stubs, FastAPI health check) — including `git init`, since there's no repo yet.

**Critical path:** Phase 0 → 1 → 2 → 5 → 6 → 7 → 8.
**Parallelizable:** Phase 3 (Code Generation Engine) and Phase 4 (Build Pipeline) can both start right after Phase 1 — they don't depend on Phase 2 (Docker/Terraform adapters).

| Phase | Delivers |
|---|---|
| 0 | Project scaffold, hexagonal skeleton, `/health` endpoint |
| 1 | Domain models + business rules, SQLite persistence adapter |
| 2 | Docker adapter (docker-py) + Terraform adapter (CDKTF) |
| 3 | LLM-based code generation engine (Anthropic + OpenAI-compatible) |
| 4 | Docker build pipeline, smart per-framework Dockerfile generation |
| 5 | Deployment orchestration, DB provisioning (Postgres/MySQL/Redis/Mongo/SQLite), Fernet-encrypted secrets |
| 6 | REST API — all routes wired via FastAPI DI |
| 7 | Next.js dashboard |
| 8 | Auth, resource limits, backups, CLI tool, one-command install, docs |

All phases (0–8) are implemented and committed.

## Build / Test Commands (apply once each phase exists — not runnable today)

These are the gates each phase must satisfy, taken from the plan; they are aspirational until the corresponding phase has been scaffolded:

- Install deps: `uv sync`
- Full test suite: `uv run pytest tests/ -v`
- Phase-scoped suite, e.g. Phase 1: `uv run pytest tests/domain/ tests/infrastructure/test_persistence.py -v`
- Single test (once test files exist): `uv run pytest path/to/test_file.py::test_name -v`
- Frontend (Phase 7+): `npm run build`

## Frontend (Phase 7+)

`frontend/` is a Next.js 15 + TypeScript + Tailwind v4 + shadcn/ui dashboard, added in Phase 7. It talks
to the backend exclusively over its public REST API (`/api/v1`) plus two WebSocket endpoints (build logs,
deployment status) — it never imports backend Python code.

- Dev: `cd frontend && npm install && npm run dev` (serves on `http://localhost:3000`)
- Build gate: `cd frontend && npm run build` (must succeed — includes typecheck + lint)
- Tests: `cd frontend && npm test` (Vitest + React Testing Library)
- API base URL: `NEXT_PUBLIC_API_URL` (defaults to `http://localhost:8000` in dev; see `.env.local.example`)
- Auth (Phase 8): OFF by default (backend behaves as unauthenticated). When
  `GARAGEDEPLOYER_API_KEY`/Basic auth is set, the client attaches `Authorization: Bearer`
  and appends `?api_key=` to WebSocket URLs; `/login` stores the key in `localStorage`.
  This is a convenience layer, not a real session boundary.

## Key Technology Decisions (from the plan's rationale table)

- **SQLite** for MVP: zero-config, fits self-hosted single-node, file-based backups.
- **docker-py over subprocess**: typed API, streaming, avoids CLI-output parsing fragility.
- **CDKTF over raw Terraform**: type-safe, Python-native, generates HCL.
- **uv over poetry/pip**: faster Rust-based resolver.
- **Fernet** for secrets: symmetric encryption, stdlib-compatible, sufficient for a home-server threat model.
