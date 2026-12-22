# Software Intelligence Platform (SIP)

[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.141+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React 19](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-6.0-3178C6?logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![Tauri 2](https://img.shields.io/badge/Tauri-2.0-24C8DB?logo=tauri&logoColor=white)](https://v2.tauri.app/)
[![Qdrant](https://img.shields.io/badge/Qdrant-v1.11.2-DC244C)](https://qdrant.tech/)
[![PostgreSQL 16](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)
[![Rich CLI](https://img.shields.io/badge/CLI-Typer%20%2B%20Rich-7B2CBF)](https://typer.tiangolo.com/)
[![Ruff](https://img.shields.io/badge/Code%20Style-Ruff-D7FF64?logo=ruff&logoColor=black)](https://docs.astral.sh/ruff/)

**Software Intelligence Platform (SIP)** is a full-stack, adaptive RAG-powered software engineering intelligence system delivered as a **FastAPI backend**, a **React 19 + Tauri 2.0 desktop/web workspace**, and a **Rich interactive developer CLI**.

SIP isolates knowledge and conversations by **domain expert**, combines **hybrid dense + lexical retrieval with cross-encoder reranking**, supports **multi-format document and codebase ingestion**, and exposes full retrieval provenance and latency diagnostics across both the UI and terminal.

---

## Table of Contents

1. [Architecture Overview](#architecture-overview)
2. [Core Capabilities](#core-capabilities)
3. [Project Structure](#project-structure)
4. [Prerequisites](#prerequisites)
5. [Configuration & Environment Variables](#configuration--environment-variables)
6. [Local Development Setup](#local-development-setup)
7. [Full-Stack Docker Deployment](#full-stack-docker-deployment)
8. [Developer CLI Reference (`sip`)](#developer-cli-reference-sip)
9. [REST API Reference](#rest-api-reference)
10. [Testing, Linting & Type Checking](#testing-linting--type-checking)

---

## Architecture Overview

```text
┌───────────────────────────────────────────────────────────────────────────────┐
│                                 Clients                                       │
│  ┌────────────────────────────────────┐   ┌────────────────────────────────┐  │
│  │  React 19 + Tauri 2.0 Desktop/Web  │   │  Rich CLI (`sip` / REPL)       │  │
│  │  • Three-zone Warm Ivory UI        │   │  • `chat`, `query`, `ingest`   │  │
│  │  • Marked + Highlight.js + KaTeX   │   │  • `doctor`, `stats`, `experts`│  │
│  └─────────────────┬──────────────────┘   └───────────────┬────────────────┘  │
└────────────────────┼──────────────────────────────────────┼───────────────────┘
                     │ HTTP / SSE                           │ Direct Container
                     ▼                                      ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│                         FastAPI Server (`sip.api.server`)                    │
│  • SecurityMiddleware (Rate Limiting + Bearer API Key Auth)                  │
│  • ObservabilityMiddleware (Request IDs, Trace/Span timing, structlog)       │
├──────────────────────────────────────────────────────────────────────────────┤
│                         ApplicationContainer (`sip.core`)                    │
│  ├── Expert System       (Lifecycle management + PostgreSQL seeder)          │
│  ├── Adaptive RAG Engine (Query -> Hybrid Retrieval -> Rerank -> Synthesis)  │
│  ├── Ingestion Service   (Universal Extractor -> MarkdownChunker -> Indexer) │
│  ├── Agent Runtime       (Tool Registry + Standard Tools)                    │
│  └── LLM Gateway         (Google Gemini API / Local Ollama)                  │
├──────────────────────────────────────────────────────────────────────────────┤
│                         Storage & Vector Backends                            │
│  ├── PostgreSQL 16       (Experts, Documents, DocumentVersions, Chunks)      │
│  ├── Qdrant              (384-dim Cosine Dense Vectors: `sip_knowledge`)     │
│  └── BM25S               (Local disk lexical index: `data/indices/bm25s`)    │
└──────────────────────────────────────────────────────────────────────────────┘
```

See [`docs/`](docs/) for the full Phase 1–10 architecture, micro-design, and implementation specifications.

---

## Core Capabilities

### 1. Domain-Scoped Expert System

- Conversations and retrieval are scoped to the active expert so unrelated domains do not bleed into answers.
- On startup, `seed_default_experts` (`src/sip/experts/seeder.py`) automatically provisions four active experts in PostgreSQL if none exist:
  - **FastAPI Expert** (`fastapi-expert`) — FastAPI, Pydantic v2, Starlette, ASGI, and async Python.
  - **Python 3.12 Expert** (`python-expert`) — Modern Python 3.12 syntax, standard library, `asyncio`, and typing.
  - **React 19 Expert** (`react-expert`) — React 19, hooks, component architecture, and TypeScript.
  - **Docker & Infrastructure Expert** (`docker-expert`) — Docker, Docker Compose, multi-stage builds, and deployment.
- Switching experts in the UI preserves each expert's separate conversation history.

### 2. Hybrid Retrieval & Cross-Encoder Reranking

- **Dense Semantic Search:** Generates 384-dimensional embeddings locally via `sentence-transformers/all-MiniLM-L6-v2` and queries Qdrant.
- **Lexical Search:** Queries a persisted `bm25s` index for exact keyword/symbol matches.
- **Cross-Encoder Reranking:** Re-scores retrieved candidates using `cross-encoder/ms-marco-MiniLM-L-6-v2` to surface the highest-signal chunks.
- **Live Evidence & Diagnostics:** Returns retrieved chunk sources, token usage, confidence evaluation, and real retrieval latency to the UI Evidence panel and CLI provenance tables.

### 3. Universal Multi-Format Ingestion

- **Web Crawling (`POST /api/ingest`):** Asynchronous frontier crawler (`HttpxFetcher` + `HtmlParser`) for ingesting documentation websites in the background.
- **Direct File Upload (`POST /api/ingest/file`):** `src/sip/ingestion/extractor.py` handles binary Data URLs, raw bytes, and text payloads across:
  - **Documents:** `.pdf` (`pypdf`), `.docx` (`python-docx`)
  - **Source Code:** `.py`, `.ts`, `.tsx`, `.js`, `.jsx`, `.java`, `.go`, `.rs`, `.c`, `.cpp`, `.h`, `.hpp`, `.cs`, `.rb`, `.php`, `.sh`, `.bash`, `.sql`, `.html`, `.xml`, `.css`, `.scss`, `Dockerfile`, `Makefile`
  - **Tabular & Structured Data:** `.csv`, `.tsv`, `.json`, `.yaml`, `.yml`, `.toml`
  - **Documentation & Text:** `.md`, `.txt`, `.rst`, `.log`
- **Composite Indexing & Integrity:** Computes a 64-character SHA-256 `content_hash` per `DocumentVersion`, chunks content with `MarkdownChunker`, and writes atomically across PostgreSQL, Qdrant, and BM25S via `CompositeProductionIndexer`.

### 4. Three-Zone Desktop & Web Workspace (`ui/`)

- **Layout & Theme:** Three-zone rounded-card layout (Navigation sidebar, Main workspace, collapsible Live Evidence panel) styled with a **Warm Ivory & Charcoal** palette (`#F7F5F0`, `#EEECE5`, `#FFFFFF`, `#41443D`, `#292D28`).
- **Rich Markdown Rendering:** `MarkdownRenderer` (`ui/src/components/MarkdownRenderer.tsx`) combines `marked`, `highlight.js`, `katex`, and `dompurify` for sanitized code blocks and mathematical equations.
- **Views:**
  - **Chat:** Expert switcher, inline `+` file upload button, streaming/synchronous responses, and live Evidence citations.
  - **Library (`LibraryView.tsx`):** Displays ingested documents persisted in PostgreSQL with chunk counts and sizes.
  - **Knowledge Base (`KnowledgeView.tsx`):** URL ingestion trigger, background job monitor, and index statistics.
  - **Settings (`SettingsView.tsx`):** Runtime configuration and diagnostics.
- **Desktop App:** Packaged with **Tauri 2.0** (`ui/src-tauri/`).

### 5. Security & Observability

- **SecurityMiddleware (`src/sip/security/middleware.py`):** Per-IP rate limiting on all routes and Bearer API key authentication on protected routes (e.g., `/api/protected`), with local workspace endpoints configured for frictionless UI access.
- **Observability (`src/sip/observability/`):** `structlog` structured logging (console in dev, JSON in production) with per-request `request_id`, `trace_id`, `span_id`, and latency instrumentation.

---

## Project Structure

```text
software-intelligence-platform/
├── src/sip/
│   ├── core/
│   │   ├── config.py              # Pydantic Settings (`SIP_*` env vars)
│   │   ├── container.py           # ApplicationContainer lifecycle & DI wiring
│   │   ├── contracts/             # Domain schemas (experts, knowledge, rag, llm)
│   │   ├── engine/                # Adaptive RAG engine, generator, cross-encoder reranker
│   │   ├── errors.py              # Typed error hierarchy
│   │   └── logging.py             # structlog configuration
│   ├── rag/                       # RAG pipeline abstractions
│   ├── knowledge/                 # Knowledge domain models
│   ├── infrastructure/
│   │   ├── database/              # SQLAlchemy async models & PostgresKnowledgeRepository
│   │   └── retrieval/             # Qdrant client, BM25S index, SentenceTransformer embeddings
│   ├── ingestion/
│   │   ├── extractor.py           # Universal multi-format extractor (PDF, DOCX, code, CSV, JSON)
│   │   ├── chunker.py             # MarkdownChunker
│   │   ├── fetcher.py             # HttpxFetcher for web crawling
│   │   ├── frontier.py            # CrawlFrontier URL queue
│   │   ├── parser.py              # HtmlParser
│   │   ├── pipeline.py            # Source ingestion pipeline
│   │   ├── indexer.py             # CompositeProductionIndexer (Postgres + Qdrant + BM25S)
│   │   └── service.py             # IngestionService (background jobs & direct file ingestion)
│   ├── experts/
│   │   └── seeder.py              # Default software expert seeder
│   ├── llm/
│   │   ├── gateway.py             # LLM provider routing
│   │   └── adapters.py            # Gemini & Ollama adapters
│   ├── agent/                     # Agent runtime services
│   ├── agents/                    # Agent abstractions
│   ├── tools/                     # Tool registry & standard tools
│   ├── api/
│   │   ├── server.py              # FastAPI app & REST/SSE endpoints
│   │   ├── bootstrap.py           # Lifespan startup/shutdown
│   │   └── dependencies.py        # FastAPI dependency injectors
│   ├── cli/
│   │   ├── main.py                # Typer CLI entry point (`sip`)
│   │   ├── repl.py                # Interactive Rich REPL (`sip chat`)
│   │   ├── doctor.py              # Environment & service diagnostics
│   │   └── visuals.py             # Rich tables, panels, & latency waterfalls
│   ├── evaluation/                # RAG evaluation & metrics
│   ├── observability/             # Middleware, tracing, & spans
│   └── security/                  # API key auth & rate limiter
├── ui/
│   ├── src/
│   │   ├── components/            # AppShell, MarkdownRenderer, StatusIndicator
│   │   ├── views/                 # ChatView, LibraryView, KnowledgeView, SettingsView
│   │   ├── hooks/                 # useApi, useChat
│   │   ├── api/                   # Typed API client
│   │   ├── styles/                # tokens.css, components.css
│   │   └── __tests__/             # Vitest + Testing Library suites
│   ├── src-tauri/                 # Tauri 2.0 Rust desktop shell
│   ├── Dockerfile                 # Multi-stage Vite + Nginx container
│   └── nginx.conf                 # Nginx reverse proxy & SPA routing
├── tests/                         # Pytest suites (agent, core, evaluation, experts, infra, ingestion, observability, security, tools, e2e)
├── docs/                          # Phase 1–10 architecture & design documents
├── Dockerfile                     # Backend Python 3.12 container
├── docker-compose.prod.yml        # Full-stack Compose (Postgres, Qdrant, Backend, Frontend)
├── alembic.ini                    # Alembic migration configuration
├── .env.example                   # Environment variable template
└── pyproject.toml                 # Dependencies, scripts (`sip`), Ruff, Mypy, & Pytest config
```

---

## Prerequisites

- **Python:** `>=3.12, <3.13`
- **Python Package Manager:** [`uv`](https://docs.astral.sh/uv/)
- **Node Package Manager:** [`pnpm`](https://pnpm.io/) (for `ui/`)
- **Backing Services:** PostgreSQL 16 and Qdrant (`v1.11.2+`)
- **LLM Access:** Either a **Google Gemini API key** or a running local **Ollama** instance
- **Optional (Desktop Build):** Rust toolchain for Tauri (`ui/src-tauri/`)

---

## Configuration & Environment Variables

Copy `.env.example` to `.env` before running locally or via Docker:

```bash
cp .env.example .env
```

| Variable                                | Default                                  | Description                                                           |
| --------------------------------------- | ---------------------------------------- | --------------------------------------------------------------------- |
| `SIP_ENV`                               | `development`                            | Runtime environment (`development` \| `production`)                   |
| `SIP_LOG_LEVEL`                         | `INFO`                                   | Log verbosity (`DEBUG`, `INFO`, `WARNING`, `ERROR`)                   |
| `SIP_LOG_FORMAT`                        | `console`                                | Log output format (`console` \| `json`)                               |
| `SIP_POSTGRES_HOST`                     | `localhost`                              | PostgreSQL hostname (`postgres` in Docker Compose)                    |
| `SIP_POSTGRES_PORT`                     | `5432`                                   | PostgreSQL port                                                       |
| `SIP_POSTGRES_DB`                       | `sip`                                    | PostgreSQL database name                                              |
| `SIP_POSTGRES_USER`                     | `sip`                                    | PostgreSQL username                                                   |
| `SIP_POSTGRES_PASSWORD`                 | `changeme`                               | PostgreSQL password                                                   |
| `SIP_QDRANT_HOST`                       | `localhost`                              | Qdrant hostname (`qdrant` in Docker Compose)                          |
| `SIP_QDRANT_PORT`                       | `6333`                                   | Qdrant HTTP API port                                                  |
| `SIP_QDRANT_API_KEY`                    | _(empty)_                                | Optional Qdrant API key                                               |
| `SIP_EMBEDDING_PROVIDER`                | `sentence_transformers`                  | Embedding backend (`sentence_transformers` \| `openai`)               |
| `SIP_EMBEDDING_MODEL`                   | `sentence-transformers/all-MiniLM-L6-v2` | HuggingFace embedding model                                           |
| `SIP_EMBEDDING_DIMENSION`               | `384`                                    | Vector dimension (must match embedding model & Qdrant)                |
| `SIP_RERANKER_PROVIDER`                 | `sentence_transformers`                  | Cross-encoder reranker backend                                        |
| `SIP_RERANKER_MODEL`                    | `cross-encoder/ms-marco-MiniLM-L-6-v2`   | Cross-encoder model ID                                                |
| `SIP_LLM_PROVIDER`                      | `gemini`                                 | Active LLM provider (`gemini` \| `ollama` \| `openai` \| `anthropic`) |
| `SIP_LLM_MODEL`                         | `gemini-3.1-flash-lite`                  | Model identifier for the selected provider                            |
| `SIP_GEMINI_API_KEY` / `GEMINI_API_KEY` | _(empty)_                                | Google Gemini API key                                                 |
| `SIP_LLM_BASE_URL`                      | _(empty)_                                | Base URL for local Ollama (e.g., `http://localhost:11434`)            |

---

## Local Development Setup

### 1. Install Dependencies

```bash
# Install backend, CLI, and dev dependencies
uv sync --extra dev

# Install frontend dependencies
pnpm --dir ui install
```

### 2. Start Backing Services

Ensure PostgreSQL 16 and Qdrant are running locally (or start just those two containers from `docker-compose.prod.yml`):

```bash
docker compose -f docker-compose.prod.yml up -d postgres qdrant
```

### 3. Run the Backend API

```bash
uv run uvicorn sip.api.server:app --host 127.0.0.1 --port 8000 --reload
```

The API will be available at `http://127.0.0.1:8000` (interactive OpenAPI docs at `http://127.0.0.1:8000/docs`).

### 4. Run the Frontend or Tauri Desktop App

```bash
# Web UI dev server (http://localhost:1420)
pnpm --dir ui dev

# Or launch the Tauri desktop application
pnpm --dir ui tauri dev
```

---

## Full-Stack Docker Deployment

`docker-compose.prod.yml` builds and orchestrates all four services (`postgres`, `qdrant`, `backend`, `frontend`) on a shared bridge network with persistent volumes (`postgres_prod_data`, `qdrant_prod_data`):

```bash
# Build and start the entire stack
docker compose -f docker-compose.prod.yml up -d --build

# Check container status and logs
docker compose -f docker-compose.prod.yml ps
docker compose -f docker-compose.prod.yml logs -f backend
```

- **Frontend (Nginx):** `http://localhost:80`
- **Backend API:** `http://localhost:8000`
- **Qdrant Dashboard:** `http://localhost:6333/dashboard`
- **PostgreSQL:** `localhost:5432`

---

## Developer CLI Reference (`sip`)

The `sip` CLI is built with **Typer** and **Rich** and exposed via `[project.scripts]` in `pyproject.toml`.

### Subcommands

| Command               | Alias             | Flags / Arguments                       | Description                                                      |
| --------------------- | ----------------- | --------------------------------------- | ---------------------------------------------------------------- |
| `sip chat`            | `sip c`, `sip -c` | —                                       | Launch the interactive Rich REPL shell with multi-turn memory    |
| `sip query "<text>"`  | `sip q "<text>"`  | `--waterfall / -w`, `--provenance / -p` | Run one-shot retrieval, provenance inspection, and LLM synthesis |
| `sip ingest <target>` | `sip in <target>` | —                                       | Ingest a local file or documentation URL                         |
| `sip stats`           | `sip st`          | —                                       | Display indexed chunk/document counts and system metrics         |
| `sip doctor`          | `sip doc`         | —                                       | Check PostgreSQL, Qdrant, embedding model, and LLM connectivity  |
| `sip experts`         | —                 | —                                       | List configured domain experts                                   |

### Interactive REPL Slash Commands (`sip chat`)

Inside the interactive shell:

- `/experts` — List available domain experts
- `/expert <name>` — Switch the active domain expert (e.g., `/expert docker`)
- `/sources` — Inspect evidence sources retrieved for the last answer
- `/waterfall` — Display latency breakdown across pipeline stages
- `/strategy <type>` — Switch retrieval strategy (`hybrid` | `dense` | `lexical`)
- `/clear` — Reset conversation turn history
- `/help` or `?` — Show command reference
- `/exit`, `/quit`, `:q` — Exit the shell

---

## REST API Reference

| Method | Endpoint                              | Auth       | Description                                                |
| ------ | ------------------------------------- | ---------- | ---------------------------------------------------------- |
| `GET`  | `/api/health`                         | Public     | Returns service health and status                          |
| `GET`  | `/api/metrics`                        | Public     | Returns runtime telemetry metrics                          |
| `GET`  | `/api/protected`                      | Bearer Key | Sample protected route for verifying API key auth          |
| `GET`  | `/api/experts`                        | Public     | List all registered domain experts                         |
| `POST` | `/api/experts`                        | Public     | Create a new domain expert                                 |
| `GET`  | `/api/experts/{expert_id}`            | Public     | Fetch details for a specific expert                        |
| `POST` | `/api/experts/{expert_id}/transition` | Public     | Transition an expert's lifecycle status                    |
| `POST` | `/api/chat`                           | Public     | Synchronous expert-scoped RAG query & synthesis            |
| `POST` | `/api/chat/stream`                    | Public     | Streaming (SSE) expert-scoped RAG chat                     |
| `POST` | `/api/agent/chat`                     | Public     | Agent runtime chat with tool execution                     |
| `POST` | `/api/ingest`                         | Public     | Trigger background URL documentation crawl                 |
| `POST` | `/api/ingest/file`                    | Public     | Ingest an uploaded file (PDF, DOCX, code, CSV, JSON, text) |
| `GET`  | `/api/ingest/jobs`                    | Public     | List active and completed ingestion jobs                   |
| `GET`  | `/api/ingest/jobs/{job_id}`           | Public     | Get status and progress of a specific ingestion job        |
| `GET`  | `/api/documents`                      | Public     | List ingested documents, sizes, and chunk counts           |
| `GET`  | `/api/knowledge/stats`                | Public     | Retrieve knowledge storage and index statistics            |

---

## Testing, Linting & Type Checking

### Backend (`pytest`, `ruff`, `mypy`)

```bash
# Run unit & integration test suites (excludes live-service e2e acceptance tests)
uv run pytest tests/ -v -k "not acceptance"

# Run the full test suite (requires live PostgreSQL, Qdrant, and configured LLM)
uv run pytest

# Lint and auto-format
uv run ruff check src tests
uv run ruff format src tests

# Strict type checking
uv run mypy src
```

### Frontend (`ui/`)

```bash
# Run Vitest unit tests
pnpm --dir ui test

# Type-check with TypeScript and build production bundle
pnpm --dir ui build
```
