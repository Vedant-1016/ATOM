# ATOM — Vedant's PA1

> **Your Personal Autonomous Intelligence.**
> A modular, stateful, human-in-the-loop personal career intelligence and automation platform.

ATOM discovers opportunities, evaluates them against your verified profile and resumes, researches companies and official contacts, prepares personalized cold emails as Gmail drafts, prepares applications, tracks the recruitment lifecycle, and learns from your feedback—while enforcing **backend-verified human approval** before any email is sent or any application is submitted.

## Stack (Free & Open-Source First)

- **Backend:** Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic
- **Database:** PostgreSQL 16 + `pgvector` (768-dim HNSW index; dialect-agnostic SQLite fallback for zero-dependency local dev/tests)
- **Agents & LLMs:** LangGraph + provider-agnostic OpenAI-compatible adapter targeting free/open-weight models (**Ollama** local models like `qwen2.5:14b` / `qwen3:14b` / `llama3.3`, or free cloud tiers like **Groq** / **OpenRouter `:free`**, plus deterministic `mock` mode for CI)
- **Embeddings:** Open-source 768-dim (`nomic-ai/nomic-embed-text-v1.5` / `BAAI/bge-base-en-v1.5`) with offline mock mode
- **Background Queue:** Celery + Celery Beat + Redis/Valkey (all free & open source)
- **File Storage:** **Cloudflare R2** (S3-compatible permanent free tier: 10 GB, 0 egress fees) via `boto3`, with MinIO / local disk fallback for dev
- **Frontend:** Next.js App Router, React, TypeScript, Tailwind CSS (dark-mode-first)
- **Deployment:** Docker + Docker Compose

## Quick Start (Local Zero-Dependency Dev Mode)

No Docker, Postgres, Gmail credentials, or paid API keys are required to run Phase 1 locally:

```bash
cp .env.example .env

# Backend
cd backend
uv sync --all-extras
uv run uvicorn app.main:app --reload --port 8000

# Frontend (new terminal)
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`. Default dev owner credentials come from `.env.example` (`OWNER_EMAIL` / `OWNER_PASSWORD`).

## Running Tests

```bash
cd backend
uv run pytest -v
```

## Documentation

- [Architecture Blueprint](docs/architecture.md)
- [Free Cloud & Model Credentials Setup](docs/setup-credentials.md)
- [Phase 1 Report](docs/phases/phase-01.md)

## Development Phases

- [x] Phase 1: Architecture, DB schema, auth, onboarding, editable profile, resume library, Agent A
- [x] Phase 2: Job discovery & company monitoring (Agent B, ATS APIs, SSRF guard, dedup, liveness, Celery Beat)
- [x] Phase 3: Semantic matching & job intelligence (Agent C, 30/25/15/15/10/5 configurable scoring, eligibility gates)
- [x] Phase 4: Company research, contact verification & cold email generation (Agents D & E, draft-only)
- [x] Phase 5: Gmail OAuth 2.0 PKCE & draft creation (encrypted vault, mock-first adapter)
- [x] Phase 6: Human approval firewall & authorized email sending (ApprovalGuard, SHA-256 snapshots, Approval Center)
- [x] Phase 7: Browser-based application preparation & authorized submission (Agent F, dry-run, batch approval)
- [x] Phase 8: Tracking, feedback, notifications & analytics (Agents G & H, live funnel & digests)
- [x] Phase 9: Comprehensive testing, security audit & deployment (E2E A→H, threat model, backup/restore, prod compose)
