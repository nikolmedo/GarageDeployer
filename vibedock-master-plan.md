# VibeDock — Master Implementation Plan

> **Para Claude Code:** Cada fase es un prompt autocontenido. Ejecutar en orden.
> No pasar a la fase siguiente sin que todos los tests de la fase actual pasen.

**Goal:** Plataforma self-hosted de "vibe coding" que permite crear aplicaciones desde lenguaje natural, las compila en imágenes Docker, y las despliega con bases de datos asociadas — todo desde un dashboard web.

**Architecture:** Hexagonal (Puertos y Adaptadores) + Clean Architecture. Núcleo de dominio puro en Python, adaptadores de infraestructura (Docker, Terraform CDK, LLMs), API REST con FastAPI, y frontend en Next.js.

**Tech Stack:** Python 3.12+, FastAPI, Docker SDK (docker-py), CDK for Terraform (cdktf), SQLAlchemy + SQLite, Next.js 15 + Tailwind + shadcn/ui, Anthropic API (Claude), uv (package manager), pytest.

**Principio rector:** El dominio NO conoce infraestructura. El core no importa Docker, ni Terraform, ni FastAPI. Solo modelos de negocio puros y puertos (interfaces).

---

## Arquitectura General

```
+--------------------------------------------------+
|                 UI ADAPTERS                       |
|  +-----------------+  +-----------------------+  |
|  |  Web Dashboard  |  |      REST API         |  |
|  |   (Next.js)     |  |     (FastAPI)         |  |
|  +--------+--------+  +-----------+-----------+  |
|           |                       |              |
+-----------+-----------------------+--------------+
|           |    APPLICATION LAYER  |              |
|           |  +-----------------+  |              |
|           +--+  Use Cases/DTOs +--+              |
|              +--------+--------+                 |
+-----------------------+--------------------------+
|                 DOMAIN CORE                       |
|  +--------------------------------------------+  |
|  |  Project o-- Service o-- Deployment        |  |
|  |  Build o-- Generation                      |  |
|  |                                            |  |
|  |  Ports (interfaces/ABCs):                  |  |
|  |    ProjectRepository                       |  |
|  |    ContainerOrchestrator                   |  |
|  |    CodeGenerator                           |  |
|  |    BuildPipeline                           |  |
|  |    DatabaseProvisioner                     |  |
|  |    SecretManager                           |  |
|  +--------------------------------------------+  |
+--------------------------------------------------+
|           INFRASTRUCTURE ADAPTERS                 |
|  +----------+ +----------+ +------+ +---------+  |
|  | Docker   | | Terraform| | LLM  | | SQLite  |  |
|  | Adapter  | | Adapter  | |Adapt.| | Adapter |  |
|  +----------+ +----------+ +------+ +---------+  |
+--------------------------------------------------+
```

## Estructura de Directorios

```
vibedock/
├── src/
│   ├── domain/                    # Nucleo hexagonal
│   │   ├── __init__.py
│   │   ├── models/                # Aggregates, Entities, Value Objects
│   │   │   ├── project.py
│   │   │   ├── service.py
│   │   │   ├── deployment.py
│   │   │   ├── build.py
│   │   │   └── generation.py
│   │   ├── ports/                 # Interfaces (ABCs)
│   │   │   ├── repository.py
│   │   │   ├── orchestrator.py
│   │   │   ├── code_generator.py
│   │   │   ├── build_pipeline.py
│   │   │   ├── db_provisioner.py
│   │   │   └── secret_manager.py
│   │   └── services/              # Domain services (pure logic)
│   │       ├── app_factory.py
│   │       └── config_generator.py
│   │
│   ├── application/               # Casos de uso + DTOs
│   │   ├── __init__.py
│   │   ├── dto/
│   │   └── use_cases/
│   │       ├── create_project.py
│   │       ├── generate_code.py
│   │       ├── build_image.py
│   │       ├── deploy_project.py
│   │       ├── add_database.py
│   │       └── monitor_project.py
│   │
│   ├── infrastructure/            # Adaptadores concretos
│   │   ├── __init__.py
│   │   ├── docker/
│   │   │   ├── adapter.py         # ContainerOrchestrator impl
│   │   │   └── client.py          # docker-py wrapper
│   │   ├── terraform/
│   │   │   ├── adapter.py         # IaC via CDKTF
│   │   │   └── templates/         # HCL templates
│   │   ├── llm/
│   │   │   ├── adapter.py         # CodeGenerator impl
│   │   │   └── providers/
│   │   │       ├── anthropic.py
│   │   │       └── openai_compat.py
│   │   ├── persistence/
│   │   │   ├── adapter.py         # ProjectRepository impl
│   │   │   ├── models.py          # SQLAlchemy ORM models
│   │   │   └── database.py        # Connection + session
│   │   └── build/
│   │       ├── adapter.py         # BuildPipeline impl
│   │       └── dockerfile_gen.py  # Dockerfile template engine
│   │
│   └── api/                       # FastAPI REST adapter
│       ├── __init__.py
│       ├── main.py                # App factory
│       ├── dependencies.py        # DI wiring
│       └── routes/
│           ├── projects.py
│           ├── generation.py
│           ├── builds.py
│           ├── deployments.py
│           └── databases.py
│
├── frontend/                      # Next.js dashboard
│   ├── src/
│   │   ├── app/
│   │   ├── components/
│   │   └── lib/
│   ├── package.json
│   └── tailwind.config.ts
│
├── tests/
│   ├── domain/
│   ├── application/
│   ├── infrastructure/
│   └── api/
│
├── terraform/                     # CDKTF Python app
│   └── main.py
│
├── pyproject.toml
├── Dockerfile
├── docker-compose.yml
└── README.md
```

---

## Fase 0: Project Scaffold & Architecture Skeleton

**Objetivo:** Crear el esqueleto completo del proyecto con todas las carpetas, configuracion de herramientas, y estructura hexagonal vacia pero compilable.

### Prompt para Claude Code — Fase 0

Your task is to scaffold a new Python project called "VibeDock" following hexagonal (ports & adapters) architecture. This is Phase 0 — skeleton only, no business logic.

**What to create:**

1. Project root with modern Python tooling: pyproject.toml using uv, Python 3.12+, with dependencies declared (fastapi, uvicorn, docker-py, cdktf, cdktf-provider-docker, sqlalchemy, aiosqlite, anthropic, pydantic, pydantic-settings, pytest, pytest-asyncio). Dev deps: ruff, mypy, black.

2. Full directory structure with __init__.py files in all Python packages (domain, application, infrastructure, api).

3. Stub port interfaces as ABCs in src/domain/ports/: ProjectRepository, ContainerOrchestrator, CodeGenerator, BuildPipeline, DatabaseProvisioner, SecretManager.

4. Domain model stubs (Pydantic/dataclass) in src/domain/models/ for Project, Service, Deployment, Build, Generation with their enums.

5. Config in src/config.py using pydantic-settings.

6. FastAPI stub in src/api/main.py with health check at GET /health.

7. One passing test: test that /health returns 200.

8. Docker config for the platform itself (Dockerfile, docker-compose.yml).

**Rules:** No business logic yet. All models are stubs. All ports are ABCs with signatures. Use type hints everywhere. Run uv sync and uv run pytest must pass. Commit: "feat: Phase 0 — project scaffold with hexagonal architecture skeleton"

---

## Fase 1: Domain Core + Persistence

**Objetivo:** Implementar el nucleo del dominio con toda la logica de negocio pura y el adaptador de persistencia SQLite.

### Prompt para Claude Code — Fase 1

You are implementing Phase 1 of VibeDock — the Domain Core with full business logic and the SQLite persistence adapter. Phase 0 scaffold is in place.

**Part A — Domain Models:** Evolve stubs into Pydantic v2 models. Project aggregate root with business rules (min one web_app, max one per DB type), status transitions, add_service/remove_service/mark_for_deployment methods. Service entity with types, port mapping, env vars, volumes. Deployment value object with container refs. Build entity with log management. Generation entity tracking LLM sessions.

**Part B — Domain Services (pure logic, no I/O):** AppFactory (create_new_project, generate_docker_compose, generate_env_file, estimate_resources). ConfigGenerator (generate_dockerfile, generate_nginx_config, generate_healthcheck).

**Part C — Persistence Adapter:** SQLAlchemy ORM models (ProjectModel, ServiceModel, DeploymentModel, BuildModel, GenerationModel). Async SQLAlchemy with aiosqlite. ProjectRepository implementation with all CRUD.

**Part D — Tests:** Test all business rules, status transitions, deployability validation, and persistence CRUD. All pass with: uv run pytest tests/domain/ tests/infrastructure/test_persistence.py -v.

**Rules:** Domain imports NOTHING from infrastructure or API. Pydantic v2 style. 100% test coverage on domain logic. Commit: "feat: Phase 1 — domain core with business logic and SQLite persistence"

---

## Fase 2: Docker + Terraform Infrastructure Adapters

**Objetivo:** Implementar los adaptadores que hablan con Docker y Terraform para gestionar contenedores, redes, volumenes e imagenes.

### Prompt para Claude Code — Fase 2

You are implementing Phase 2 of VibeDock — Docker and Terraform infrastructure adapters. Phases 0-1 complete.

**Part A — Docker Adapter:** docker-py client wrapper with async (asyncio.to_thread). ContainerOrchestrator implementation: deploy (create network, pull/build images, create containers, wire dependencies), stop (cleanup), get_status (aggregate container states), create_network (scoped bridge).

**Part B — Terraform Adapter:** CDKTF-based IaC adapter: generate_terraform_config (generates CDKTF Python code per project), apply/destroy/plan. Each project gets its own stack under data/terraform/{id}/.

**Part C — Local Docker Registry:** Support for local image registry (push/pull).

**Part D — Tests:** Mock docker-py, test all orchestrator methods, test CDKTF code generation, test Terraform CLI mocks.

**Rules:** Use docker-py, not subprocess. Use CDKTF Python bindings. Async wrapper for Docker ops. Proper error handling with domain exceptions. uv run pytest tests/infrastructure/ -v must pass. Commit: "feat: Phase 2 — Docker and Terraform infrastructure adapters"

---

## Fase 3: Code Generation Engine

**Objetivo:** Implementar el motor de "vibe coding" — toma lenguaje natural y genera codigo de aplicacion completo usando LLMs.

### Prompt para Claude Code — Fase 3

You are implementing Phase 3 of VibeDock — the Code Generation Engine. Phases 0-2 complete.

**Part A — LLM Providers:** Anthropic Claude provider with streaming and rate limit handling. OpenAI-compatible provider with same interface as fallback.

**Part B — Code Generator Adapter:** Implement CodeGenerator port. generate(prompt, context) -> GeneratedCode (build system prompt, call LLM, parse structured response). iterate(feedback, current_code) -> GeneratedCode.

**Part C — Code Writing & Validation:** code_writer.py writes generated files to data/projects/{id}/. validator.py checks structure, Dockerfile presence, scans for hardcoded secrets.

**Part D — Prompt Templates:** System prompt templates for different app types (web_app, api_backend, fullstack, with_database). Guide LLM to produce well-structured code with Dockerfile, error handling, and env var usage.

**Part E — Tests:** Mock LLM, test parsing, iteration, code writing, validation.

**Rules:** Never send real user code in test mocks. Configurable model selection. Isolated project directories. Security scan for hardcoded secrets. uv run pytest tests/infrastructure/test_llm_adapter.py -v must pass. Commit: "feat: Phase 3 — code generation engine with LLM integration"

---

## Fase 4: Build Pipeline

**Objetivo:** Implementar el pipeline que toma codigo generado y produce imagenes Docker.

### Prompt para Claude Code — Fase 4

You are implementing Phase 4 of VibeDock — the Docker Build Pipeline. Phases 0-3 complete.

**Part A — Dockerfile Generator:** Smart Dockerfile generation per framework (Node/Next.js, Python/FastAPI/Flask, Go, static). Multi-stage builds, non-root user, health checks, proper layer caching.

**Part B — Build Adapter:** Implement BuildPipeline port. build(project, code) -> BuildResult with streaming logs. get_logs(build_id) -> log entries. Build context management (.dockerignore, tar).

**Part C — Image Management:** Tagging strategy (latest, versioned, timestamped). Image pruning (keep N most recent). Size tracking.

**Part D — Build Queue:** In-process queue (one build at a time for resource-constrained servers).

**Part E — Tests:** Dockerfile generation per framework. Build with mock docker client. Image tagging and pruning.

**Rules:** Non-blocking builds. Multi-stage Dockerfiles only. All images run as non-root. uv run pytest tests/infrastructure/test_build_adapter.py -v must pass. Commit: "feat: Phase 4 — Docker build pipeline with smart Dockerfile generation"

---

## Fase 5: Deployment Orchestration + Database Provisioning

**Objetivo:** Orquestador que despliega aplicaciones con sus bases de datos, redes, y volumenes — todo interconectado.

### Prompt para Claude Code — Fase 5

You are implementing Phase 5 of VibeDock — Deployment Orchestration and Database Provisioning. Phases 0-4 complete.

**Part A — Database Provisioner:** Implement DatabaseProvisioner port. provision(db_type, project_id) -> DatabaseInfo for PostgreSQL, MySQL, Redis, MongoDB, SQLite. get_connection_string(db_id) -> str. Health check before returning. Persistent volumes.

**Part B — Secret Manager:** Implement SecretManager port. Fernet symmetric encryption. generate/store/retrieve/rotate/delete secrets. Encrypted JSON storage.

**Part C — Deployment Orchestrator:** Main DeployProject use case. Steps: load project, validate, provision DBs first, create network, start in dependency order (topological sort), run health checks, return Deployment. Rollback on failure.

**Part D — Reverse Proxy Integration:** Detect Traefik/Caddy. Generate proxy config or use port mapping. Port allocation tracking.

**Part E — Monitoring:** Container stats (CPU, memory, network). Resource aggregation. Log streaming.

**Part F — Tests:** Provision each DB type (mocked Docker). Secret encryption cycle. Full deploy flow. Rollback on failure. Dependency ordering.

**Rules:** Auto-generated passwords. Secrets encrypted at rest. DB persistent volumes. Health checks before starting dependents. Cleanup on failure. uv run pytest tests/infrastructure/test_db_provisioner.py tests/infrastructure/test_secret_manager.py tests/application/test_deploy_project.py -v must pass. Commit: "feat: Phase 5 — deployment orchestration with database provisioning and secrets"

---

## Fase 6: REST API (FastAPI)

**Objetivo:** Exponer toda la funcionalidad a traves de una API REST con FastAPI, inyeccion de dependencias, y OpenAPI.

### Prompt para Claude Code — Fase 6

You are implementing Phase 6 of VibeDock — the REST API layer with FastAPI. Phases 0-5 complete.

**Part A — Dependency Injection:** Wire all adapters via FastAPI Depends(): get_project_repository, get_container_orchestrator, get_code_generator, get_build_pipeline, get_db_provisioner, get_secret_manager.

**Part B — API Routes:** projects.py (CRUD), generation.py (trigger/status/iterate), builds.py (trigger/status/logs via WebSocket), deployments.py (deploy/stop/status), databases.py (provision/connect/remove), system.py (health/resources/images/containers).

**Part C — Main App:** CORS, lifespan (init DB, verify Docker), exception handlers (404/503/422/400), request logging, OpenAPI docs at /docs.

**Part D — WebSocket Events:** Real-time broadcast for build progress and deployment status.

**Part E — Tests:** TestClient tests for all endpoints. Lifecycle test (create -> generate -> build -> deploy).

**Rules:** Proper HTTP status codes. Pydantic request/response models. Streaming via WebSockets. API versioned at /api/v1/. uv run pytest tests/api/ -v must pass. Commit: "feat: Phase 6 — REST API with FastAPI, all endpoints wired"

---

## Fase 7: Dashboard UI (Next.js)

**Objetivo:** Dashboard web moderno para crear y gestionar apps con una interfaz fluida.

### Prompt para Claude Code — Fase 7

You are implementing Phase 7 of VibeDock — the Dashboard UI with Next.js. Phases 0-6 complete.

**Part A — Setup:** Next.js 15 + TypeScript + Tailwind CSS v4 + shadcn/ui. Brand colors: deep purple #5B2D8E + cyan #00D4FF.

**Part B — Pages:** Dashboard Home (project grid, stats, empty state). New App Wizard (name + description + natural language prompt). Project Detail (tabs: Overview, Code, Builds, Deployments, Databases, Logs). System Page (Docker info, resources).

**Part C — Components:** ProjectCard, StatusBadge, ServiceList, PromptInput, GenerationProgress, CodeViewer, IterationPanel, BuildLog, DeploymentCard, ResourceGauge, ContainerLog, LoadingSkeleton, ErrorBoundary, Toast.

**Part D — API Client:** Typed fetch-based client. SWR or TanStack Query for data fetching. WebSocket helpers.

**Part E — Docker:** Frontend service in docker-compose.yml with nginx reverse proxy.

**Part F — Tests:** Component tests with Vitest + React Testing Library.

**Rules:** shadcn/ui for all components. Dark mode by default. Loading/error/empty states everywhere. WebSockets for real-time. Responsive. npm run build must succeed. Commit: "feat: Phase 7 — Next.js dashboard UI with full project lifecycle management"

---

## Fase 8: Polish, Hardening & Production Readiness

**Objetivo:** Autenticacion, limites, backups, documentacion, y one-command install.

### Prompt para Claude Code — Fase 8

You are implementing Phase 8 of VibeDock — Polish, Hardening & Production Readiness. Phases 0-7 complete.

**Part A — Auth:** API key (Bearer token) auth, optional basic auth, middleware, login page if enabled.

**Part B — Resource Limits:** Container CPU/memory limits. Disk space monitoring with warnings. Build and generation timeouts. Stuck process detection.

**Part C — Resilience:** Structured logging (JSON). Docker daemon recovery. Transaction management with rollback.

**Part D — Backup & Restore:** Export all project configs, secrets, metadata as tar.gz. Restore from backup.

**Part E — CLI Tool:** vibedock command: serve, list, create, logs, system. Built with click or typer.

**Part F — One-Command Install:** curl | bash install script. Complete docker-compose.yml. Multi-arch images (amd64 + arm64 for RPi).

**Part G — Docs:** Comprehensive README, user guide, configuration reference.

**Part H — Final Tests:** End-to-end smoke test. Performance baseline.

**Rules:** Auth optional by default. Never log secrets. Multi-arch Docker images. One-command install on Debian/Ubuntu and Raspberry Pi OS. uv run pytest tests/ -v all pass. Commit: "feat: Phase 8 — production hardening, auth, backups, docs, and one-command install"

---

## Summary: Phase Dependencies

```
Phase 0: Scaffold
   |
Phase 1: Domain + Persistence
   |
Phase 2: Docker + Terraform Adapters
   |
   +---- Phase 3: Code Generation Engine
   |     |
   |     +---- Phase 4: Build Pipeline
   |           |
   +---- Phase 5: Deployment + DB Provisioning
         |
         Phase 6: REST API (uses everything above)
         |
         Phase 7: Dashboard UI (uses REST API)
         |
         Phase 8: Polish & Hardening
```

**Critical path:** 0 -> 1 -> 2 -> 5 -> 6 -> 7 -> 8
**Parallelizable:** Phase 3 and 4 can start after Phase 1 (don't need Phase 2)

---

## Technology Decisions Rationale

| Decision | Rationale |
|----------|-----------|
| **Python + FastAPI** | Docker SDK first-class, CDKTF Python bindings, huge AI/LLM ecosystem |
| **SQLite (MVP)** | Zero config, perfect for self-hosted single-node, file-based backups |
| **docker-py vs subprocess** | Typed API, error handling, streaming, no CLI parsing fragility |
| **CDKTF vs raw Terraform** | Type-safe, Python-native, generates HCL automatically |
| **Next.js + shadcn/ui** | Modern React patterns, beautiful components out of the box, Tailwind |
| **uv vs poetry/pip** | 10-100x faster, modern lockfile, Rust-based resolver |
| **Pydantic v2** | Runtime validation, JSON Schema, FastAPI native integration |
| **Fernet for secrets** | Symmetric encryption, simple, stdlib-compatible, good enough for home server |

---

*Plan created: 30 June 2026. For execution with Claude Code using each phase's standalone prompt.*