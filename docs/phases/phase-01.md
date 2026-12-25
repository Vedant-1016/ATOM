# Phase 1 Report — Foundation, Onboarding, Profile & Resume Library

**Repository:** `https://github.com/Vedant-1016/ATOM` (`/Users/vedant_shah/ATOM`)
**Status:** Complete & Verified — Awaiting review before starting Phase 2.

## 1. Architecture Decisions Implemented
- **Free & Open-Source LLM Stack:** Provider-agnostic `OpenAICompatLLMClient` (`app/integrations/llm/openai_compat_client.py`) targeting Ollama (local open-weight models such as `qwen2.5:14b` / `qwen3:14b` / `llama3.3`), Groq free tier, or OpenRouter `:free` models, with deterministic `mock` mode for CI/offline dev.
- **Open-Source 768-dim Embeddings:** `EmbeddingService` supports `ollama` (`nomic-embed-text`), `sentence_transformers` (`nomic-ai/nomic-embed-text-v1.5` / `BAAI/bge-base-en-v1.5`), and deterministic 768-dim hash embeddings in `mock` mode, storing `embedding_model` and `embedding_dim` metadata on every vector.
- **Free Cloud File Storage:** Unified `StorageBackend` supporting **Cloudflare R2** (S3-compatible permanent free tier: 10 GB storage, $0 egress) and MinIO via `boto3`, plus `local` disk fallback for dev. Path traversal blocked at the storage layer.
- **Background Queue:** Celery + Celery Beat + Redis/Valkey (all free & open source) configured in `.env.example`, `pyproject.toml` (`[celery]` extra), and `docker-compose.yml`.
- **Database Schema & Portability:** All 28 normalized tables implemented in SQLAlchemy 2.0 with dialect-agnostic types (`PortableUUID`, `PortableJSON`, `PortableStringList`, `PortableVector(768)`) targeting PostgreSQL 16 + `pgvector` natively while allowing zero-dependency SQLite local dev/testing.

## 2. Completed Work
- Monorepo scaffold: `.env.example`, `.gitignore`, `Makefile`, `README.md`, `docker-compose.yml`, `infra/postgres/init-extensions.sql`, `docs/architecture.md`, `docs/setup-credentials.md`.
- Complete 28-table ORM schema + verified Alembic migration (`c8c6d35a3f42_initial_schema.py` — `upgrade head` / `downgrade base` / `upgrade head` verified).
- Security primitives: PBKDF2-HMAC-SHA256 password hashing, HS256 JWT + HttpOnly cookie session auth, Fernet encryption helper, PDF magic-byte/MIME/size/filename validation, automatic secret redaction in structured JSON logs, security headers middleware.
- Idempotent seed (`app/db/seed.py`) with Vedant's starting details (B.Tech ICT, Dhirubhai Ambani University, 4 career tracks, 6 starting skills) and **zero invented projects or experiences**.
- **Agent A (Career Profile Agent):** Parses PDF text, extracts skills/links/education/GPA/graduation date, flags missing fields, chunks & embeds resumes (768-dim), recommends the best resume per job/track, and **never** silently overwrites verified profile facts (`POST /resumes/{id}/apply-parsed` requires explicit `confirm_apply=true`).
- FastAPI v1 API: Health, Auth, Profile & Onboarding status, Career Tracks/Skills/Projects/Experiences CRUD, Resume Library upload/download/update/archive/apply-parsed/recommend, Activity Log, Settings & Automation Pause/Resume kill switch.
- Next.js dark-mode-first frontend: **Overview**, **Career Profile / Onboarding**, **Resume Library**, **Activity Log**, and **Settings** fully wired to the backend API, plus clearly marked Phase 2–8 placeholders for upcoming navigation sections.

## 3. Verification Results
- **Alembic Migration Cycle:** `upgrade head` → `downgrade base` → `upgrade head` passed.
- **Backend Tests (`pytest`):** 15 / 15 passed (auth, unauthenticated blocking, zero-fabrication seed, editable profile & onboarding completeness, pause/resume audit, CRUD & duplicate prevention, PDF validation & path traversal rejection, duplicate SHA-256 detection, no silent overwrite, explicit confirmation merge, resume recommendation, password hashing, Fernet round-trip, log secret redaction, local & mocked Cloudflare R2 S3 storage).
- **Linter (`ruff`):** All checks passed.
- **Frontend Build:** Verified after `npm install` (see final assistant message).

## 4. Known Notes & Remaining Items (Outside Phase 1 Scope)
- Docker, PostgreSQL, Redis, and Ollama are not installed on this local Mac, so Phase 1 was verified locally using the SQLite zero-dependency fallback and `mock` LLM/embedding/storage modes; Docker Compose + `pgvector` HNSW indexes will be validated once Docker/Postgres is available.
- Live open-source LLM calls (`LLM_MODE=openai_compat`) and Cloudflare R2 (`STORAGE_BACKEND=s3`) are implemented and ready for credentials via `.env` (R2 covered by mocked S3 unit test).
- Default dev owner credentials in `.env.example` should be changed before any shared/hosted deployment.
- Notice one harmless Starlette deprecation warning in pytest (`httpx` vs `httpx2`).

## 5. Next Step — Phase 2
After your review and approval, Phase 2 will implement:
- Companies & Watchlist CRUD + UI (Mode 1: Company-First)
- Job Preferences (Mode 2: Role-First)
- Official ATS adapters (Greenhouse, Lever, Ashby, YC Jobs) + polite HTML fallback
- SSRF/URL policy guard, canonical deduplication, active-link liveness verification
- Celery Beat scheduled discovery tasks + Opportunities UI
