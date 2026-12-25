# ATOM — Vedant's PA1: Architecture Blueprint

> **Personal Autonomous Intelligence Agent** — *"Your Personal Autonomous Intelligence."*
> Pre-implementation specification covering Architecture, Folder Structure, Database Schema, API & Agent Contracts, Human-in-the-Loop Security, and the 9-Phase Build Plan.
> **Status:** Approved with updates — Phase 1 in progress inside `https://github.com/Vedant-1016/ATOM` (`/Users/vedant_shah/ATOM`).

---

## 1. System Architecture & Engineering Trade-offs

### 1.1 Architectural Style

ATOM is built as a **modular monolith with dedicated async worker pools and a deterministic Action Execution Firewall**—not a swarm of chatty microservices.

Why?
- **Atomic HITL guarantees:** Approval checks, snapshot verification, idempotency locks, and audit writes happen inside a single PostgreSQL transaction.
- **Operational simplicity:** One deployable backend image runs the API server and specialized Celery queues (`default`, `discovery`, `llm`, `email`, `browser`), all easily deployable via Docker Compose.
- **Clear extraction seams:** Each domain module (`discovery`, `matching`, `research`, `email`, `applications`, `tracking`, `learning`, `approvals`) communicates via typed Pydantic interfaces and repository layers, making later service extraction straightforward if ever needed.

### 1.2 High-Level Architecture Diagram

```mermaid
flowchart LR
    User["Vedant (Next.js Dashboard)"] -->|HTTPS / REST + SSE| API["FastAPI Backend"]

    subgraph ControlPlane["Core Backend & Security"]
        API --> Auth["Auth & RBAC Guard"]
        API --> Firewall["HITL Approval Firewall (ActionGuard)"]
        API --> Pause["Automation Pause Switch"]
    end

    subgraph DataLayer["State & Storage"]
        PG[("PostgreSQL 16 + pgvector")]
        Redis[("Redis 7 (Broker + Rate Limits)")]
        ObjStore[("Object Storage (Local / MinIO / S3)")]
    end

    subgraph AgentLayer["LangGraph Orchestrator & Workers"]
        Beat["Celery Beat Scheduler"] --> Redis
        Redis --> WDiscovery["Discovery Worker (APIs / BS4)"]
        Redis --> WLLM["LLM Worker (Agents A-E, G-H)"]
        Redis --> WEmail["Email Worker (Drafts / Sync)"]
        Redis --> WBrowser["Browser Worker (Playwright, conc=1-2)"]
    end

    subgraph External["External Services (Mocked in Dev/Test)"]
        Gemini["Gemini API (Tiered Models)"]
        ATS["ATS Boards (Greenhouse / Lever / Ashby)"]
        Web["Public Official Career & Contact Pages"]
        Gmail["Gmail API (OAuth 2.0)"]
    end

    API --> PG
    Firewall --> PG
    WDiscovery --> ATS
    WDiscovery --> Web
    WLLM --> Gemini
    WEmail --> Gmail
    WBrowser --> ATS
    WBrowser --> Web

    WDiscovery --> PG
    WLLM --> PG
    WEmail --> PG
    WBrowser --> PG
    API --> ObjStore
    WBrowser --> ObjStore

    Firewall -->|"Only with valid unconsumed approval"| WEmail
    Firewall -->|"Only with valid unconsumed approval"| WBrowser
```

### 1.3 Technology Stack & Key Trade-off Decisions

| Layer | Selection | Trade-off / Rationale |
|---|---|---|
| **Backend** | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0 | Fast async I/O, strict runtime validation for LLM structured outputs, native OpenAPI docs for the TypeScript frontend. |
| **Agent Orchestration** | LangGraph + `langgraph-checkpoint-postgres` + provider-agnostic OpenAI-compatible client | Durable stateful workflows with native human-approval interrupts and zero vendor lock-in. |
| **Model Tiering (Free & Open-Source)** | **Ollama** local open-weight models (`qwen3:14b` / `qwen2.5:14b` / `llama3.3` primary, `qwen2.5:3b` light) or free cloud OpenAI-compatible tiers (**Groq**, **OpenRouter `:free`**, **Cloudflare Workers AI**), plus `mock` for CI | 100% free & open-source first. Every agent's base URL and model name are env-configurable so you always run the strongest free open-weight model available. |
| **Embeddings** | Open-source **768-dim** model (`nomic-ai/nomic-embed-text-v1.5` or `BAAI/bge-base-en-v1.5` via Ollama / `sentence-transformers`), deterministic mock in CI | Free forever, high quality semantic retrieval, stored with `embedding_model` and `embedding_dim` metadata in `pgvector`. |
| **Database** | PostgreSQL 16 + `pgvector` (HNSW index) | Avoids operating a separate vector DB while keeping relational constraints, metadata filters, and vector search inside ACID transactions. SQLAlchemy dialect-agnostic types also allow zero-dependency SQLite dev/unit tests when Postgres is unavailable locally. |
| **Queue & Scheduler** | Redis 7 / Valkey + **Celery** (with Celery Beat, BSD-3-Clause free & open source) | *Trade-off vs. Dramatiq:* Dramatiq is slightly lighter, but Celery provides mature Beat scheduling, dedicated per-queue routing (isolating heavy Playwright workers), native retry backoff, and rich monitoring out of the box. |
| **Scraping / ATS** | Official public ATS JSON APIs first (`httpx`), BeautifulSoup4 second, Playwright last | Greenhouse, Lever, and Ashby expose reliable public board JSON endpoints. Using APIs first reduces breakage, respects site protections, and cuts Playwright memory overhead drastically. |
| **Email** | Gmail API + OAuth 2.0 + encrypted refresh tokens | Uses `gmail.compose` (drafts) and `gmail.readonly` (reply tracking); `gmail.send` is strictly fenced behind the backend Approval Firewall. Local dev defaults to `GMAIL_MODE=mock` (or Mailpit SMTP adapter) so real Gmail is never touched during development. |
| **Frontend** | Next.js (App Router), React, TypeScript, Tailwind CSS, TanStack Query, Recharts | Strong typing generated from OpenAPI schema, responsive dark-mode-first UI, SSE stream for real-time Approval Center & Activity Log updates. |
| **File Storage (Free Cloud)** | **Cloudflare R2** (S3-compatible permanent free tier: 10 GB storage, 0 egress fees) via `boto3`, with **MinIO** (free OSS container) / local disk fallback for dev | Unified `StorageBackend` interface keeps uploaded resume PDFs and preview screenshots portable across local dev and free-tier cloud storage with SHA-256 content hashes. |
| **Deployment** | Docker + Docker Compose | Reproducible local stack (`api`, `worker-default`, `worker-llm`, `worker-discovery`, `worker-email`, `worker-browser`, `beat`, `postgres`, `redis`, `frontend`, `mailpit`). |

### 1.4 End-to-End Lifecycle State Machine

ATOM enforces two coupled state machines: a high-level **HITL Orchestration State** (on approvals/workflows) and a granular **Application Lifecycle State** (on `applications` / `job_openings`).

```mermaid
stateDiagram-v2
    [*] --> DISCOVERED
    DISCOVERED --> EVALUATED: Agent C scoring
    EVALUATED --> REJECTED: Below threshold or user reject
    EVALUATED --> SHORTLISTED: Meets rules + score
    SHORTLISTED --> PREPARED: Contact/Draft/Form preview ready
    PREPARED --> AWAITING_APPROVAL: Snapshot hashed + Approval row created
    AWAITING_APPROVAL --> PREPARED: User edits (invalidates old hash)
    AWAITING_APPROVAL --> REJECTED: User rejects (logged to Agent H)
    AWAITING_APPROVAL --> APPROVED: User approves exact snapshot before expiry
    APPROVED --> AWAITING_APPROVAL: Expired or hash mismatch detected
    APPROVED --> EXECUTED: Firewall verifies + single-use lock + external call succeeds
    EXECUTED --> TRACKED: Agent G monitors replies & follow-ups
    TRACKED --> AWAITING_APPROVAL: Follow-up draft prepared (needs fresh approval)
    TRACKED --> [*]
```

Granular `applications.lifecycle_status` values:
`discovered`, `evaluated`, `shortlisted`, `contact_identified`, `email_drafted`, `awaiting_approval`, `email_sent`, `application_prepared`, `application_submitted`, `response_received`, `interview_scheduled`, `rejected`, `offer_received`, `closed`.

### 1.5 Mock-First Safety Modes

All external side effects have explicit environment flags defaulting to safe modes:
- `GMAIL_MODE`: `mock` (default) | `sandbox` (test account only) | `live`
- `BROWSER_SUBMIT_MODE`: `dry_run` (default — fills form & saves screenshot, never clicks submit) | `live`
- `LLM_MODE`: `mock` (for deterministic CI tests) | `live`
- `DISCOVERY_MODE`: `fixtures` (for CI) | `live`
- `AUTOMATION_PAUSED`: Runtime database toggle (global kill switch + per-workflow switches).

---

## 2. Complete Monorepo Folder Structure

Proposed location: `/Users/vedant_shah/atom/`

```text
atom/
├── .env.example                       # Documented env vars (never real secrets)
├── .gitignore
├── Makefile                           # dev, migrate, test, lint, typecheck, seed
├── docker-compose.yml                 # Full local stack
├── docker-compose.prod.yml            # Hardened production overrides
├── README.md
│
├── docs/
│   ├── architecture.md                # Living copy of this blueprint
│   ├── setup-credentials.md           # Google Cloud OAuth & Gemini setup guide
│   ├── security-threat-model.md       # Prompt injection, SSRF, HITL invariants
│   ├── backup-and-recovery.md         # pg_dump, WAL, restore drill runbook
│   └── phases/                        # Per-phase design & review reports
│       └── phase-01.md ... phase-09.md
│
├── infra/
│   ├── postgres/
│   │   └── init-extensions.sql        # Enables pgvector, pgcrypto, pg_trgm
│   ├── nginx/
│   │   └── nginx.conf                 # Optional reverse proxy, TLS, headers
│   └── scripts/
│       ├── backup_db.sh
│       └── restore_db.sh
│
├── backend/
│   ├── pyproject.toml                 # Dependencies, ruff, mypy, pytest config
│   ├── alembic.ini
│   ├── Dockerfile
│   ├── Dockerfile.browser             # Playwright + Chromium image (non-root)
│   │
│   ├── alembic/
│   │   ├── env.py
│   │   └── versions/                  # Sequential migrations
│   │
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py                    # FastAPI app factory, middleware, lifespan
│   │   │
│   │   ├── core/
│   │   │   ├── config.py              # Pydantic Settings (env validation)
│   │   │   ├── logging.py             # Structured JSON logs + secret redaction
│   │   │   ├── exceptions.py          # Typed domain exceptions & error codes
│   │   │   ├── rate_limit.py          # Redis sliding-window rate limiter
│   │   │   ├── events.py              # Redis Pub/Sub -> SSE event bus
│   │   │   └── metrics.py             # Health/readiness & Prometheus counters
│   │   │
│   │   ├── security/
│   │   │   ├── auth.py                # Session JWT / HttpOnly cookies, password hash
│   │   │   ├── crypto.py              # Fernet / AES-256-GCM envelope encryption
│   │   │   ├── approval_guard.py      # HITL firewall: hash, expiry, scope, single-use
│   │   │   ├── snapshots.py           # Canonical JSON serializer + SHA-256 hashing
│   │   │   ├── prompt_guard.py        # Untrusted content isolation & injection checks
│   │   │   ├── url_policy.py          # SSRF guard, scheme/IP/domain allowlist
│   │   │   └── file_validation.py     # PDF magic bytes, size cap, filename sanitize
│   │   │
│   │   ├── db/
│   │   │   ├── base.py                # SQLAlchemy DeclarativeBase + mixins
│   │   │   ├── session.py             # Async & sync session factories
│   │   │   └── seed.py                # Initial Vedant profile seed (editable)
│   │   │
│   │   ├── models/                    # SQLAlchemy 2.0 ORM models
│   │   │   ├── user.py                # users, user_profiles, oauth_credentials
│   │   │   ├── career.py              # career_tracks, skills, projects, experiences
│   │   │   ├── resume.py              # resumes, resume_chunks
│   │   │   ├── company.py             # companies, company_watchlists
│   │   │   ├── job.py                 # job_preferences, job_openings, job_matches
│   │   │   ├── contact.py             # recruiter_contacts
│   │   │   ├── email.py               # email_drafts, email_threads, email_attachments
│   │   │   ├── application.py         # applications, application_answers
│   │   │   ├── approval.py            # approval_batches, approvals, idempotency_keys
│   │   │   ├── governance.py          # activity_logs, agent_runs, scheduled_tasks
│   │   │   └── intelligence.py        # feedback, learned_preferences, notifications
│   │   │
│   │   ├── schemas/                   # Pydantic v2 request/response & agent schemas
│   │   │   ├── common.py
│   │   │   ├── auth.py
│   │   │   ├── profile.py
│   │   │   ├── resume.py
│   │   │   ├── company.py
│   │   │   ├── job.py
│   │   │   ├── matching.py
│   │   │   ├── contact.py
│   │   │   ├── email.py
│   │   │   ├── application.py
│   │   │   ├── approval.py
│   │   │   ├── feedback.py
│   │   │   ├── analytics.py
│   │   │   └── settings.py
│   │   │
│   │   ├── api/
│   │   │   ├── deps.py                # DB session, current user, pause/permission deps
│   │   │   └── v1/
│   │   │       ├── router.py
│   │   │       ├── auth.py
│   │   │       ├── profile.py
│   │   │       ├── career_tracks.py
│   │   │       ├── resumes.py
│   │   │       ├── companies.py
│   │   │       ├── discovery.py
│   │   │       ├── jobs.py
│   │   │       ├── contacts.py
│   │   │       ├── emails.py
│   │   │       ├── applications.py
│   │   │       ├── approvals.py
│   │   │       ├── activity.py
│   │   │       ├── feedback.py
│   │   │       ├── notifications.py
│   │   │       ├── analytics.py
│   │   │       ├── settings.py
│   │   │       ├── events.py          # SSE live stream
│   │   │       └── health.py
│   │   │
│   │   ├── services/                  # Deterministic business logic (no direct LLM prompts)
│   │   │   ├── storage.py             # Local / S3-MinIO file storage abstraction
│   │   │   ├── pdf_parser.py          # PyMuPDF/pdfplumber text + layout extraction
│   │   │   ├── embeddings.py          # Embedding provider wrapper + dim validation
│   │   │   ├── deduplication.py       # Canonical URL + content hash + simhash dedup
│   │   │   ├── scoring.py             # Deterministic eligibility + weighted match math
│   │   │   ├── approval_service.py    # Create, edit/invalidate, approve, reject, batch
│   │   │   ├── execution_service.py   # Sole caller of gmail_send & browser_submit
│   │   │   ├── audit_service.py       # Append-only activity_logs writer
│   │   │   ├── notification_service.py# In-app + daily digest generator
│   │   │   └── analytics_service.py   # Funnel metrics, hit rates, response latency
│   │   │
│   │   ├── integrations/              # External I/O adapters (each has Mock impl)
│   │   │   ├── llm/
│   │   │   │   ├── base.py
│   │   │   │   ├── gemini_client.py   # google-genai structured output + token tracking
│   │   │   │   └── mock_client.py
│   │   │   ├── ats/
│   │   │   │   ├── base.py
│   │   │   │   ├── greenhouse.py      # Public board JSON + form schema reader
│   │   │   │   ├── lever.py           # Public postings JSON + form reader
│   │   │   │   ├── ashby.py           # Public job board API
│   │   │   │   ├── yc_jobs.py         # Public Y Combinator job source
│   │   │   │   └── generic_html.py    # Polite BeautifulSoup/Playwright fallback
│   │   │   ├── gmail/
│   │   │   │   ├── base.py
│   │   │   │   ├── oauth.py           # OAuth 2.0 PKCE flow & token refresh
│   │   │   │   ├── client.py          # Drafts, read threads, gated send
│   │   │   │   └── mock_client.py     # In-memory / DB-backed test adapter
│   │   │   └── browser/
│   │   │       ├── base.py
│   │   │       ├── playwright_runner.py # Hardened headless runner, trace/screenshot
│   │   │       ├── form_adapters/     # greenhouse, lever, ashby, generic portal
│   │   │       └── mock_runner.py
│   │   │
│   │   ├── agents/                    # LangGraph stateful agents (zero side-effect send/submit tools)
│   │   │   ├── state.py               # Shared TypedDict / Pydantic graph states
│   │   │   ├── orchestrator.py        # Top-level career pipeline graph + interrupts
│   │   │   ├── profile_agent.py       # Agent A
│   │   │   ├── discovery_agent.py     # Agent B
│   │   │   ├── matching_agent.py      # Agent C
│   │   │   ├── research_agent.py      # Agent D
│   │   │   ├── email_agent.py         # Agent E
│   │   │   ├── application_agent.py   # Agent F (prepares preview only)
│   │   │   ├── tracking_agent.py      # Agent G
│   │   │   ├── learning_agent.py      # Agent H
│   │   │   └── prompts/               # Versioned system prompt templates
│   │   │
│   │   └── workers/                   # Celery app, Beat schedule & task wrappers
│   │       ├── celery_app.py
│   │       ├── beat_schedule.py
│   │       └── tasks/
│   │           ├── discovery_tasks.py
│   │           ├── matching_tasks.py
│   │           ├── research_tasks.py
│   │           ├── email_tasks.py
│   │           ├── application_tasks.py
│   │           ├── tracking_tasks.py
│   │           └── maintenance_tasks.py # Expire approvals, check link liveness, digests
│   │
│   └── tests/
│       ├── conftest.py                # Ephemeral Postgres/pgvector + mocked externals
│       ├── fixtures/                  # Sample PDFs, ATS JSON, HTML, injection payloads
│       ├── unit/
│       ├── integration/
│       ├── security/                  # HITL bypass, hash tamper, replay, SSRF, injection
│       └── e2e/                       # Full pipeline with mock Gmail & local form portal
│
└── frontend/
    ├── package.json
    ├── next.config.ts
    ├── tsconfig.json
    ├── tailwind.config.ts
    ├── Dockerfile
    ├── public/
    │   └── atom-mark.svg
    └── src/
        ├── app/
        │   ├── layout.tsx             # Dark-mode-first root shell, sidebar, top bar
        │   ├── globals.css
        │   ├── page.tsx               # 1. Overview Dashboard
        │   ├── onboarding/page.tsx    # First-run editable profile & resume setup
        │   ├── opportunities/page.tsx # 2. Opportunities (+ [id] detail drawer/page)
        │   ├── watchlist/page.tsx     # 3. Company Watchlist
        │   ├── resumes/page.tsx       # 4. Resume Library & track mapping
        │   ├── emails/page.tsx        # 5. Cold Emails & Drafts
        │   ├── applications/page.tsx  # 6. Applications Lifecycle
        │   ├── approvals/page.tsx     # 7. Approval Center (primary HITL surface)
        │   ├── activity/page.tsx      # 8. Activity Log & audit trail
        │   ├── analytics/page.tsx     # 9. Analytics & funnel charts
        │   └── settings/page.tsx      # 10. Settings, scoring weights, pause, OAuth
        ├── components/
        │   ├── layout/                # Sidebar, Header, PauseBanner, NotificationBell
        │   ├── approvals/             # ApprovalCard, DiffPreview, BatchApprovalModal
        │   ├── opportunities/         # JobCard, MatchBreakdown, EligibilityBadges
        │   ├── emails/                # EmailPreview, ContactEvidenceBadge
        │   ├── applications/          # FormPreview, UnknownQuestionResolver, StatusTimeline
        │   ├── resumes/               # ResumeUploader, ParsedProfileDiff
        │   ├── charts/                # FunnelChart, MatchDistribution, ResponseRateChart
        │   └── ui/                    # Reusable accessible primitives
        ├── hooks/                     # TanStack Query hooks + useEventStream (SSE)
        ├── lib/                       # API client, generated OpenAPI types, formatters
        └── types/
```

---

## 3. Database Schema (PostgreSQL 16 + `pgvector`)

### 3.1 Conventions
- Primary keys: `UUID` (generated via UUIDv7 in app layer for index locality).
- Timestamps: `TIMESTAMPTZ` in UTC (`created_at`, `updated_at`).
- All user-owned tables carry `user_id UUID NOT NULL REFERENCES users(id)` for clean tenancy isolation.
- External facts carry `source_url`, `source_evidence`, and `last_verified_at`.
- `approvals` snapshot fields and `activity_logs` are immutable once written; `updated_at` on `approvals` only reflects status transition metadata (`approved_at`, `executed_at`, etc.).
- Vector dimension: `EMBEDDING_DIM` (default `768`, stored alongside `embedding_model TEXT`).

### 3.2 Entity-Relationship Overview

```mermaid
erDiagram
    USERS ||--|| USER_PROFILES : has
    USERS ||--o{ CAREER_TRACKS : configures
    USERS ||--o{ RESUMES : uploads
    RESUMES ||--o{ RESUME_CHUNKS : splits_into
    USERS ||--o{ COMPANY_WATCHLISTS : tracks
    COMPANIES ||--o{ COMPANY_WATCHLISTS : listed_in
    COMPANIES ||--o{ JOB_OPENINGS : posts
    COMPANIES ||--o{ RECRUITER_CONTACTS : employs
    JOB_OPENINGS ||--o{ JOB_MATCHES : scored_as
    CAREER_TRACKS ||--o{ JOB_MATCHES : evaluates
    RESUMES ||--o{ JOB_MATCHES : recommended_for
    JOB_OPENINGS ||--o{ APPLICATIONS : spawns
    RECRUITER_CONTACTS ||--o{ EMAIL_DRAFTS : targeted_by
    JOB_OPENINGS ||--o{ EMAIL_DRAFTS : references
    EMAIL_DRAFTS ||--o{ EMAIL_THREADS : continues
    APPLICATIONS ||--o{ APPLICATION_ANSWERS : contains
    APPROVAL_BATCHES ||--o{ APPROVALS : groups
    USERS ||--o{ APPROVALS : authorizes
    USERS ||--o{ ACTIVITY_LOGS : audited_in
    USERS ||--o{ FEEDBACK : submits
```

### 3.3 Core Tables Specification

| Table | Key Columns & Types | Indexes, Constraints & Notes |
|---|---|---|
| **`users`** | `id`, `email UNIQUE`, `password_hash`, `role` (`owner`/`admin`), `is_active`, `automation_paused BOOLEAN`, `automation_paused_reason`, `automation_paused_at`, `created_at` | Supports single-user immediately, multi-user ready. |
| **`user_profiles`** | `id`, `user_id UNIQUE FK`, `full_name`, `degree`, `university`, `graduation_date`, `gpa`, `bio`, `location`, `work_authorization`, `links JSONB` (github, linkedin, website, scholar), `academic_interests TEXT[]`, `technical_interests TEXT[]`, `extra_facts JSONB`, `version INT` | Seeded with Vedant's starting details (editable; never silently mutated by agents). |
| **`oauth_credentials`** | `id`, `user_id FK`, `provider` (`gmail`), `account_email`, `encrypted_access_token BYTEA`, `encrypted_refresh_token BYTEA`, `scopes TEXT[]`, `expires_at`, `revoked_at`, `key_version` | Unique `(user_id, provider, account_email)`. Encrypted via AES-256-GCM/Fernet; never exposed to LLMs or API responses. |
| **`career_tracks`** | `id`, `user_id FK`, `name`, `slug`, `description`, `target_roles TEXT[]`, `priority INT`, `is_active`, `default_resume_id FK NULL` | Unique `(user_id, slug)`. E.g. AI/ML Engineering, AI Research, Quant Research, Quant Finance. |
| **`skills`** | `id`, `user_id FK`, `name`, `category` (`language`/`ml`/`math`/`finance`/`tool`), `proficiency` (`beginner`/`intermediate`/`advanced`/`expert`), `source` (`user`/`resume_confirmed`), `verified BOOLEAN`, `evidence_note` | Unique `(user_id, lower(name))`. Only confirmed facts enter matching as verified. |
| **`projects`** | `id`, `user_id FK`, `title`, `summary`, `tech_stack TEXT[]`, `role`, `impact_metrics`, `repo_url`, `demo_url`, `start_date`, `end_date`, `track_ids UUID[]`, `embedding vector(768)`, `embedding_model`, `verified BOOLEAN` | HNSW index on `embedding` (`vector_cosine_ops`). Used by Agent E to pick genuinely relevant projects. |
| **`experiences`** | `id`, `user_id FK`, `type` (`internship`/`research`/`hackathon`/`leadership`/`extracurricular`), `organization`, `title`, `location`, `start_date`, `end_date`, `is_current`, `highlights TEXT[]`, `tech_stack TEXT[]`, `verified BOOLEAN`, `embedding vector(768)` | Ensures zero fabrication in emails and applications. |
| **`resumes`** | `id`, `user_id FK`, `label`, `version_tag`, `storage_key`, `original_filename`, `file_sha256`, `file_size_bytes`, `mime_type`, `parsed_text`, `parsed_structured JSONB`, `parse_status` (`pending`/`parsed`/`failed`), `missing_fields JSONB`, `target_track_ids UUID[]`, `role_keywords TEXT[]`, `is_default`, `embedding vector(768)`, `embedding_model`, `is_archived` | Unique `(user_id, file_sha256)` to avoid duplicate uploads. |
| **`resume_chunks`** | `id`, `resume_id FK`, `section` (`education`/`experience`/`project`/`skill`), `chunk_text`, `chunk_index`, `embedding vector(768)`, `embedding_model` | HNSW index; improves fine-grained job-to-resume semantic comparison. |
| **`companies`** | `id`, `name`, `canonical_domain UNIQUE NULL`, `website_url`, `careers_url`, `ats_provider` (`greenhouse`/`lever`/`ashby`/`custom`/`none`), `ats_board_token`, `logo_url`, `industry`, `company_type` (`startup`/`big_tech`/`quant`/`research_lab`/`university`), `description`, `hq_location`, `metadata JSONB`, `last_researched_at` | Deduplicated by `canonical_domain` or normalized name + ATS token. |
| **`company_watchlists`** | `id`, `user_id FK`, `company_id FK`, `career_track_id FK NULL`, `priority` (`low`/`medium`/`high`/`critical`), `is_active`, `check_interval_minutes`, `preference_boost NUMERIC(4,2)`, `notes`, `last_checked_at`, `last_status` | Unique `(user_id, company_id)`. Powers Mode 1 (Company-First). |
| **`job_preferences`** | `id`, `user_id FK`, `career_track_id FK NULL`, `name`, `desired_roles TEXT[]`, `required_keywords TEXT[]`, `excluded_keywords TEXT[]`, `preferred_skills TEXT[]`, `industries TEXT[]`, `locations TEXT[]`, `work_modes TEXT[]` (`remote`/`hybrid`/`onsite`), `job_types TEXT[]` (`internship`/`full_time`/`research`), `min_compensation NUMERIC`, `compensation_currency`, `eligibility_constraints JSONB`, `scoring_weights JSONB` (defaults: skill `0.30`, alignment `0.25`, eligibility `0.15`, location `0.15`, company `0.10`, comp `0.05`), `min_shortlist_score NUMERIC(5,2)`, `is_active` | Powers Mode 2 (Role-First) + configurable per-track scoring. `CHECK` constraint validates weight sum ≈ 1.0. |
| **`job_openings`** | `id`, `company_id FK`, `external_id`, `canonical_hash UNIQUE`, `title`, `description_raw`, `description_clean`, `required_skills TEXT[]`, `preferred_skills TEXT[]`, `eligibility_text`, `experience_level`, `min_years_exp NUMERIC`, `location_raw`, `locations_normalized TEXT[]`, `work_mode`, `job_type`, `compensation_min`, `compensation_max`, `compensation_currency`, `compensation_raw`, `posted_at`, `deadline_at`, `apply_url`, `source_url`, `source_type` (`greenhouse`/`lever`/`ashby`/`yc`/`career_page`/`wellfound`/`university`/`research_lab`/`api`), `discovery_mode` (`company_first`/`role_first`/`both`), `status` (`active`/`expired`/`closed`/`unreachable`), `last_verified_at`, `embedding vector(768)`, `embedding_model`, `raw_injection_flag BOOLEAN` | Unique `(source_type, company_id, external_id)` where external_id not null; unique `canonical_hash` for cross-source dedup. Indexes on `(status, posted_at DESC)`, HNSW on `embedding`, GIN on `required_skills`. |
| **`job_matches`** | `id`, `user_id FK`, `job_opening_id FK`, `career_track_id FK NULL`, `recommended_resume_id FK NULL`, `overall_score NUMERIC(5,2)`, `score_breakdown JSONB`, `semantic_similarity NUMERIC(5,4)`, `eligibility_passed BOOLEAN`, `eligibility_concerns JSONB`, `match_reasons JSONB`, `missing_skills JSONB`, `recommended_action` (`shortlist`/`monitor`/`skip`/`manual_review`), `confidence NUMERIC(4,3)`, `uncertainty_notes TEXT`, `scoring_weights_snapshot JSONB`, `model_used`, `evaluated_at`, `user_override_status` | Unique `(user_id, job_opening_id, career_track_id)`. Fully explainable scoring audit. |
| **`recruiter_contacts`** | `id`, `company_id FK`, `full_name`, `title`, `department`, `team_name`, `email`, `email_domain`, `linkedin_url`, `contact_type` (`recruiter`/`hr`/`hiring_manager`/`researcher`/`general`), `verification_status` (`verified`/`probable`/`unverified`), `source_url NOT NULL`, `source_evidence NOT NULL`, `domain_matches_company BOOLEAN`, `confidence NUMERIC(4,3)`, `verified_at`, `do_not_contact BOOLEAN` | Unique `(company_id, lower(email))` where email not null. DB check: `verified` requires non-empty `source_url` & `source_evidence`. |
| **`email_drafts`** | `id`, `user_id FK`, `job_opening_id FK NULL`, `company_id FK`, `recipient_contact_id FK`, `resume_id FK NULL`, `email_type` (`internship`/`research_internship`/`ai_ml`/`quant`/`recruiter`/`hiring_manager`/`follow_up`), `to_email`, `cc_emails TEXT[]`, `bcc_emails TEXT[]`, `subject`, `body_text`, `body_html`, `supporting_links JSONB`, `source_evidence JSONB`, `confidence NUMERIC(4,3)`, `uncertainty_notes TEXT`, `gmail_draft_id`, `gmail_thread_id`, `gmail_message_id`, `status` (`draft_local`/`draft_gmail`/`awaiting_approval`/`approved`/`sent`/`rejected`/`failed`), `parent_draft_id FK NULL`, `version INT`, `approval_id FK NULL`, `sent_at` | `CHECK` constraint enforces `recipient_contact_id` verification check in service layer; never auto-creates outbound send for `unverified`. |
| **`email_threads`** | `id`, `user_id FK`, `gmail_thread_id UNIQUE`, `company_id FK NULL`, `application_id FK NULL`, `email_draft_id FK NULL`, `subject`, `last_message_at`, `last_sender`, `message_count INT`, `classification` (`reply_positive`/`reply_neutral`/`interview_invite`/`rejection`/`auto_reply`/`unrelated`), `summary`, `needs_follow_up BOOLEAN`, `recommended_follow_up_at`, `last_synced_at` | Drives Agent G reply monitoring and follow-up suggestions. |
| **`applications`** | `id`, `user_id FK`, `job_opening_id FK`, `resume_id FK NULL`, `job_match_id FK NULL`, `portal_type` (`greenhouse`/`lever`/`ashby`/`custom`/`email`), `application_url`, `lifecycle_status` (14-state enum), `orchestration_state` (9-state HITL enum), `external_application_id`, `confirmation_text`, `preview_screenshot_key`, `form_schema_snapshot JSONB`, `submitted_at`, `response_received_at`, `interview_at`, `next_follow_up_at`, `last_error`, `version INT`, `UNIQUE(user_id, job_opening_id)` | DB-level unique constraint `(user_id, job_opening_id)` physically prevents duplicate applications! |
| **`application_answers`** | `id`, `application_id FK`, `field_key`, `field_label`, `field_type` (`text`/`textarea`/`select`/`radio`/`checkbox`/`file`/`url`), `is_required BOOLEAN`, `proposed_value`, `value_source` (`profile`/`resume`/`llm_grounded`/`user_input`/`unknown`), `needs_user_input BOOLEAN`, `uncertainty_note`, `user_confirmed_value`, `confirmed_at` | Unknown/ambiguous fields flagged explicitly; blocks submission approval until resolved. |
| **`approval_batches`** | `id`, `user_id FK`, `batch_type` (`application_submit`), `title`, `item_count INT`, `status` (`pending`/`partially_approved`/`approved`/`executed`/`rejected`/`expired`), `expires_at`, `approved_at`, `created_at` | Groups a fixed, visible set of prepared applications; each item still carries its own `approvals` row. |
| **`approvals`** | `id`, `user_id FK`, `batch_id FK NULL`, `action_type` (`email_send`/`application_submit`/`profile_core_edit`), `permission_scope`, `entity_type`, `entity_id`, `title`, `rationale`, `uncertainty_summary JSONB`, `expected_outcome`, `action_snapshot JSONB NOT NULL`, `snapshot_hash CHAR(64) NOT NULL`, `status` (`pending`/`approved`/`rejected`/`expired`/`invalidated`/`executing`/`executed`/`failed`), `idempotency_key UNIQUE NOT NULL`, `created_at`, `expires_at NOT NULL`, `decided_at`, `decision_note`, `consumed_at`, `executed_at`, `execution_result JSONB`, `failure_reason`, `version INT` | Partial index on `(user_id, status, expires_at)` WHERE `status = 'pending'`. `snapshot_hash` is SHA-256 of canonicalized `action_snapshot`. |
| **`idempotency_keys`** | `key TEXT PRIMARY KEY`, `user_id FK`, `operation`, `request_hash CHAR(64)`, `response_snapshot JSONB`, `status` (`in_progress`/`completed`/`failed`), `created_at`, `expires_at` | Guarantees atomic once-only execution across retries and concurrent workers. |
| **`activity_logs`** | `id`, `user_id FK`, `actor_type` (`user`/`agent`/`system`/`executor`), `actor_name`, `event_type`, `entity_type`, `entity_id`, `approval_id FK NULL`, `severity` (`info`/`warning`/`error`/`security`), `summary`, `details JSONB` (redacted), `source_url`, `created_at` | Append-only audit table (no `UPDATE`/`DELETE` granted to app role in prod). Indexed on `(user_id, created_at DESC)` and `(entity_type, entity_id)`. |
| **`feedback`** | `id`, `user_id FK`, `target_type` (`job_match`/`email_draft`/`contact`/`resume_choice`/`application`/`approval`), `target_id`, `signal` (`approve`/`reject`/`edit`/`thumbs_up`/`thumbs_down`/`override_resume`), `reason_category`, `comment`, `before_state JSONB`, `after_state JSONB`, `processed_by_agent BOOLEAN`, `created_at` | Feeds Agent H learning loop without altering verified profile facts. |
| **`learned_preferences`** | `id`, `user_id FK`, `preference_type` (`role_affinity`/`company_affinity`/`rejection_pattern`/`email_style`/`resume_mapping`), `key`, `value JSONB`, `confidence NUMERIC(4,3)`, `evidence_count INT`, `supporting_feedback_ids UUID[]`, `status` (`suggested`/`active`/`disabled`), `user_reviewed_at` | User can inspect, edit, disable, or delete every learned preference. |
| **`scheduled_tasks`** | `id`, `user_id FK`, `task_key UNIQUE`, `task_name`, `celery_task`, `cron_expr`, `payload JSONB`, `is_enabled`, `last_run_at`, `next_run_at`, `last_status`, `last_error` | DB-configurable schedules (watchlist checks, role discovery, Gmail sync, approval expiry, daily digest). |
| **`agent_runs`** | `id`, `user_id FK`, `agent_name`, `graph_thread_id`, `trigger_type`, `model_used`, `input_tokens INT`, `output_tokens INT`, `estimated_cost_usd NUMERIC(10,6)`, `status`, `error_message`, `started_at`, `finished_at` | Full observability for LangGraph execution and token-usage tracking. |
| **`notifications`** | `id`, `user_id FK`, `type` (`new_opportunity`/`approval_reminder`/`email_reply`/`application_confirmation`/`follow_up_due`/`daily_summary`/`security_alert`), `title`, `body`, `entity_type`, `entity_id`, `is_read`, `read_at`, `created_at` | Paired with notification preferences in `user_profiles` / settings table (`notification_preferences` JSONB). |

---

## 4. API Endpoints & Agent Interfaces

### 4.1 REST API Surface (`/api/v1`)

All endpoints require authentication (except `/health`, `/auth/login`, `/auth/oauth/callback`), enforce rate limits, validate inputs via Pydantic v2, and return consistent error envelopes `{ error: { code, message, details, request_id } }`.

| Domain | Endpoints |
|---|---|
| **Auth & Onboarding** | `POST /auth/login`, `POST /auth/logout`, `GET /auth/me`, `GET /onboarding/status`, `POST /onboarding/complete` |
| **Profile & Career Context** | `GET/PATCH /profile`, `GET/POST /career-tracks`, `PATCH/DELETE /career-tracks/{id}`, `GET/POST /skills`, `PATCH/DELETE /skills/{id}`, `GET/POST /projects`, `PATCH/DELETE /projects/{id}`, `GET/POST /experiences`, `PATCH/DELETE /experiences/{id}` |
| **Resumes** | `GET /resumes`, `POST /resumes/upload` (multipart PDF), `GET /resumes/{id}`, `PATCH /resumes/{id}` (track/role mapping), `DELETE /resumes/{id}` (archive), `POST /resumes/{id}/reparse`, `POST /resumes/{id}/apply-parsed` (user-confirmed merge into profile), `GET /resumes/{id}/download` |
| **Companies & Watchlist** | `GET/POST /companies`, `GET/PATCH /companies/{id}`, `POST /companies/{id}/research`, `GET/POST /watchlist`, `PATCH/DELETE /watchlist/{id}`, `POST /watchlist/{id}/check-now` |
| **Discovery & Jobs** | `GET/POST /preferences` (Mode 2 + scoring weights), `PATCH/DELETE /preferences/{id}`, `POST /discovery/run` (mode: `company_first`/`role_first`/`both`), `GET /jobs` (filter, search, sort by score/date), `GET /jobs/{id}`, `POST /jobs/{id}/verify-active`, `POST /jobs/{id}/re-evaluate`, `PATCH /jobs/{id}/status` |
| **Contacts (Recruiters)** | `GET /contacts`, `GET /companies/{id}/contacts`, `POST /contacts` (manual verified entry), `PATCH /contacts/{id}` (including `do_not_contact`), `POST /contacts/{id}/verify` |
| **Cold Emails & Gmail** | `GET /emails/drafts`, `POST /emails/drafts/generate` (invokes Agent E), `GET/PATCH /emails/drafts/{id}` (editing invalidates linked approval), `POST /emails/drafts/{id}/save-to-gmail`, `POST /emails/drafts/{id}/request-approval`, `GET /emails/threads`, `POST /emails/sync` |
| **Applications** | `GET /applications`, `GET /applications/{id}`, `POST /applications/prepare` (invokes Agent F — preview only), `PATCH /applications/{id}/answers` (user answers flagged questions), `POST /applications/{id}/request-approval`, `GET /applications/{id}/preview-screenshot`, `PATCH /applications/{id}/lifecycle` |
| **Approval Center (HITL)** | `GET /approvals` (filter by status/type), `GET /approvals/{id}` (full snapshot + diff + uncertainties), `POST /approvals/{id}/approve` (requires `snapshot_hash` echo + explicit confirm), `POST /approvals/{id}/reject`, `POST /approvals/{id}/edit`, `POST /approvals/batches` (fixed visible set of applications), `POST /approvals/batches/{id}/approve` (requires explicit list of item IDs + hashes) |
| **Activity & Audit** | `GET /activity` (chronological, filterable by actor/event/entity/severity), `GET /agent-runs` (token usage & cost) |
| **Feedback & Learning** | `POST /feedback`, `GET /learned-preferences`, `PATCH /learned-preferences/{id}` (approve/edit/disable), `DELETE /learned-preferences/{id}` |
| **Notifications & Analytics** | `GET /notifications`, `POST /notifications/{id}/read`, `POST /notifications/read-all`, `GET /analytics/overview`, `GET /analytics/funnel`, `GET /analytics/matching`, `GET /analytics/outreach`, `GET /analytics/tokens` |
| **Settings & Control** | `GET/PATCH /settings/notifications`, `GET/PATCH /settings/schedules`, `GET/PATCH /settings/scoring-weights`, `GET /settings/gmail/status`, `POST /settings/gmail/connect`, `POST /settings/gmail/disconnect`, `POST /settings/automation/pause`, `POST /settings/automation/resume`, `GET /events/stream` (SSE), `GET /health/live`, `GET /health/ready` |

> **Critical API Invariant:** There is **no** `/emails/send` or `/applications/submit` endpoint that executes directly. Outbound execution happens **solely** through `POST /approvals/{id}/approve` (or `POST /approvals/batches/{id}/approve`), which routes through `ApprovalGuard` → `ExecutionService`.

### 4.2 Specialized Agent Contracts

Every agent runs inside a typed LangGraph node with **explicitly scoped tools**. No LLM agent is ever granted `gmail_send` or `browser_submit` tools.

| Agent | Input Schema | Output Schema | Permitted Tools | Forbidden Actions |
|---|---|---|---|---|
| **A — Career Profile** | `ResumeUploadEvent` or `ProfileUpdateRequest` | `ExtractedProfileCandidate` (skills, projects, experiences, education, `missing_fields[]`, `recommended_track_ids[]`, `resume_role_fit`) | `pdf_text_reader`, `profile_repo_read`, `embed_text` | Cannot overwrite verified profile fields without user confirmation; never invents qualifications. |
| **B — Job Discovery** | `DiscoveryRunRequest` (`mode`, `watchlist_ids`, `preference_ids`) | `DiscoveredJobBatch` (normalized openings, `canonical_hash`, `source_url`, `is_active`, `dedup_stats`) | `ats_api_clients` (Greenhouse/Lever/Ashby/YC), `polite_html_fetcher`, `url_policy_check`, `dedup_service` | Cannot bypass CAPTCHAs/auth/rate limits; cannot ignore robots/access denials. |
| **C — Job Intelligence & Matching** | `job_opening_id`, `user_profile_snapshot`, `career_tracks[]`, `resumes[]`, `scoring_weights`, `learned_preferences[]` | `JobMatchEvaluation` (`overall_score`, `breakdown`, `eligibility_passed`, `match_reasons[]`, `missing_skills[]`, `eligibility_concerns[]`, `recommended_resume_id`, `recommended_action`, `confidence`, `uncertainty_notes`) | `deterministic_eligibility_check`, `pgvector_similarity`, `weighted_score_calc` | Cannot shortlist solely on title keywords; cannot fabricate missing skills. |
| **D — Company & Recruiter Research** | `company_id`, `job_opening_id?` | `ResearchReport` (company summary, relevant teams, `contacts[]` classified `VERIFIED` / `PROBABLE` / `UNVERIFIED`, `source_url`, `source_evidence`, `verified_at`) | `official_site_fetcher`, `careers_contact_extractor`, `url_policy_check` | **Never** guesses or synthesizes email addresses; never tags a contact `VERIFIED` without an explicit official source URL & quote. |
| **E — Cold Email** | `job_opening_id?`, `company_id`, `recipient_contact_id`, `email_type`, `resume_id`, `learned_email_style` | `ColdEmailDraftOutput` (`subject`, `body_text`, `supporting_links[]`, `cited_projects[]`, `source_evidence[]`, `confidence`, `uncertainty_notes`) | `profile_repo_read`, `project_matcher`, `gmail_create_draft` (only if contact is `VERIFIED`, or `PROBABLE` with explicit warning flag) | **Never** sends emails; never drafts outreach to `UNVERIFIED` contacts; never fabricates experience/metrics. |
| **F — Job Application** | `job_opening_id`, `resume_id`, `profile_snapshot` | `ApplicationPreviewOutput` (`form_fields[]`, `proposed_answers[]`, `unknown_questions[]`, `validation_errors[]`, `preview_screenshot_key`, `handoff_required`, `handoff_reason`) | `playwright_inspect_and_fill_dry_run`, `profile_repo_read`, `file_hash_reader` | **Never** clicks Submit; **never** bypasses OTP/CAPTCHA/login (sets `handoff_required=true`); never fabricates unknown answers; checks duplicate lock first. |
| **G — Application Tracking** | `gmail_sync_batch` or `application_id` | `TrackingUpdate` (`thread_classifications[]`, `lifecycle_transitions[]`, `follow_up_recommendations[]`, `follow_up_draft_requests[]`) | `gmail_read_threads`, `application_repo_read`, `notification_create` | Cannot send follow-ups without creating a new draft + fresh approval record. |
| **H — Feedback & Learning** | `feedback_events[]` | `PreferenceSuggestions` (`suggested_learned_preferences[]`, `evidence_summary`, `confidence`) | `feedback_repo_read`, `learned_preferences_upsert_suggested` | **Never** modifies `user_profiles`, `skills`, `projects`, or `experiences`. |

### 4.3 Deterministic Matching Formula (Agent C)

```text
overall_score = 100 * (
    w_skill       * technical_skill_score      // default 0.30 (hybrid required/preferred coverage + resume chunk cosine)
  + w_alignment   * career_alignment_score     // default 0.25 (responsibility-level LLM reasoning + track similarity)
  + w_eligibility * eligibility_score          // default 0.15 (hard gates: graduation, location/visa, degree, min years)
  + w_location    * location_work_mode_score   // default 0.15 (remote/hybrid/onsite + city preference)
  + w_company     * company_preference_score   // default 0.10 (watchlist priority + learned company affinity)
  + w_comp        * compensation_score         // default 0.05 (neutral 0.5 when undisclosed, scaled if disclosed)
)
```
All weights are editable per track in Settings and snapshotted onto each `job_matches` row so historical scores remain explainable. Hard eligibility failures cap or flag the match regardless of keyword overlap.

---

## 5. Human Approval & Security Architecture

### 5.1 Defense-in-Depth HITL Firewall

```mermaid
sequenceDiagram
    participant Agent as Agent E / Agent F
    participant DB as PostgreSQL
    participant UI as Approval Center UI
    participant Guard as ApprovalGuard (Backend)
    participant Exec as ExecutionService
    participant Ext as Gmail API / Playwright

    Agent->>DB: Save Draft or Application Preview
    Agent->>DB: Create Approval (status=pending, canonical action_snapshot, SHA-256 snapshot_hash, expires_at, idempotency_key)
    UI->>DB: Fetch Approval + Full Snapshot Preview
    Note over UI: User inspects exact recipient, subject, body, attachments/answers, rationale & uncertainties
    UI->>Guard: POST /approvals/{id}/approve (client echoes snapshot_hash)
    Guard->>DB: BEGIN + SELECT ... FOR UPDATE (row lock)
    Guard->>Guard: Verify: 1) User owns record  2) Automation not paused  3) Permission scope valid
    Guard->>Guard: Verify: 4) status == pending  5) NOT expired  6) consumed_at IS NULL
    Guard->>Guard: Verify: 7) Recompute SHA-256(live entity) == stored snapshot_hash == echoed hash
    alt Any check fails
        Guard->>DB: Mark invalidated/expired + Log security audit event
        Guard-->>UI: 409 Conflict / 403 Forbidden (Zero external calls)
    else All checks pass
        Guard->>DB: Transition status='executing', set consumed_at=now(), COMMIT
        Guard->>Exec: Enqueue idempotent execution (idempotency_key)
        Exec->>Ext: Perform exact approved send / submit
        Ext-->>Exec: Confirmation ID / Message ID
        Exec->>DB: Update status='executed', store receipt, write append-only activity_log
    end
```

### 5.2 Separate Authorization Scopes
Every approval and user confirmation maps to one explicit scope:
- `email_send`: Authorizes sending one exact email draft (`to`, `cc`, `bcc`, `subject`, `body`, `attachment_sha256s`, `gmail_draft_id`).
- `application_submit`: Authorizes submitting one exact application (`apply_url`, `portal_type`, `resume_sha256`, every `field_key -> value` answer).
- `batch_approve`: Authorizes a **fixed, visible manifest** of fully prepared `application_submit` items—each item keeps its own `approvals` row and individual `snapshot_hash`. Rejecting one item does not block valid siblings unless requested.
- `profile_core_edit`: Requires explicit confirmation before parsed resume suggestions alter `user_profiles`, `skills`, `projects`, or `experiences`.

### 5.3 Snapshot Invalidation Rules
Any modification **after** an approval is requested or approved—editing email text, swapping the attached resume, modifying an application answer, changing a recipient—triggers a DB service hook that:
1. Marks any linked `pending`/`approved` approval row as `invalidated`.
2. Increments the entity's `version`.
3. Writes an `activity_logs` entry (`approval_invalidated_by_mutation`).
4. Requires creating a fresh approval with a new `snapshot_hash` and `idempotency_key`.

### 5.4 Security Controls Matrix

| Threat | Control Implemented |
|---|---|
| **Prompt Injection** (malicious instructions hidden in JDs, emails, or web pages) | All external text wrapped in typed data blocks with strict system delimiters; Pydantic schema validation rejects unexpected actions; LLM never holds side-effect tools; `prompt_guard` flags instruction-like patterns (`raw_injection_flag`) and logs security events. |
| **Unauthorized / Reused / Expired / Tampered Approvals** | Enforced deterministically in `ApprovalGuard` inside PostgreSQL `FOR UPDATE` transactions with SHA-256 snapshot hash, TTL (`24h` email, `12h` application), `consumed_at IS NULL`, and unique `idempotency_key`. |
| **Duplicate Applications** | DB `UNIQUE(user_id, job_opening_id)` constraint + idempotency key check before browser runner launches. |
| **SSRF / Internal Network Probing** | `url_policy.py` enforces `http`/`https` only, resolves DNS before fetch, blocks RFC1918/loopback/link-local/cloud metadata (`169.254.169.254`), caps redirects & response size. |
| **Credential Exposure** | OAuth tokens encrypted at rest (Fernet/AES-256-GCM with versioned key); Gmail passwords never collected; secrets redacted in structured logs; LLM prompt builders have zero access to credential repositories. |
| **Malicious Resume Uploads** | PDF magic-byte check (`%PDF-`), max size cap (10 MB), UUID storage key (no path traversal), sandboxed text extraction without JS/macro execution. |
| **Least-Privilege OAuth** | Request only `gmail.compose`, `gmail.readonly`, and `gmail.send` (optionally defer `gmail.send` until Phase 6!). Tokens revocable from Settings. |
| **Abuse / Runaway Workers** | Redis sliding-window rate limits on API + per-domain polite crawl throttling + daily email/application caps + instant global **Automation Pause** switch checked inside both API and every Celery worker task. |
| **Data Loss / Recovery** | Daily encrypted `pg_dump` + WAL archiving strategy, versioned S3/MinIO object storage for resumes & receipts, documented restore drill in `docs/backup-and-recovery.md`. |

---

## 6. Phase-by-Phase Implementation Plan

For **every** phase, we will follow the required loop: *explain architecture → implement → write tests → execute tests → fix errors → update docs → report completed work & remaining issues → wait for your review before advancing.*

| Phase | Scope & Deliverables | Key Tests & Exit Criteria |
|---|---|---|
| **Phase 1: Foundation, Onboarding, Profile & Resumes** | Monorepo scaffold, Docker Compose (`postgres+pgvector`, `redis`, `api`, `frontend`), Alembic migrations (full core schema), Auth, editable Vedant profile seed, Career Tracks, Skills/Projects/Experiences CRUD, PDF Resume Library upload/parsing/chunking/embeddings, Agent A (reviewable parse diff), Next.js dark-mode shell + Onboarding, Resume Library & Settings basics. | Migration up/down tests, PDF validation (bad MIME/oversize/corrupt), Agent A missing-field detection, no silent profile overwrite, auth/CORS tests. |
| **Phase 2: Job Discovery & Company Monitoring** | Companies & Watchlist UI/API, Job Preferences (Mode 1 + Mode 2), ATS adapters (Greenhouse, Lever, Ashby, YC) + polite HTML fallback, URL/SSRF guard, canonical deduplication, active-link liveness checker, Celery Beat scheduled workers, Discovery Activity Logs, Opportunities & Company Watchlist UI. | Duplicate opening dedup (same job across sources), expired listing detection, SSRF block tests, polite backoff & worker retry tests. |
| **Phase 3: Semantic Matching & Job Intelligence** | `pgvector` HNSW matching pipeline, deterministic eligibility engine, configurable 30/25/15/15/10/5 scoring service, Agent C (Gemini Helium / tiered mock in CI) producing full explainability + uncertainty + resume recommendation, Opportunities detail view with match breakdown & overrides. | Incorrect job matching tests (keyword trap with poor responsibilities/eligibility), weight reconfiguration tests, missing resume info handling, prompt injection inside JD test. |
| **Phase 4: Company Research, Contact Verification & Cold Emails** | Agent D (official pages only, `VERIFIED` / `PROBABLE` / `UNVERIFIED` with mandatory evidence & timestamp), Agent E (grounded personalized cold emails for all 7 types, cited projects/links, uncertainty notes), Cold Emails UI with evidence badges & draft editor. | Invalid/guessed recruiter contact rejection, domain mismatch warning, zero-fabrication grounding test, prompt injection in company page test, unverified contact block. |
| **Phase 5: Gmail Integration & Draft Creation** | OAuth 2.0 PKCE flow, encrypted token vault (`oauth_credentials`), `GmailClient` + `MockGmailClient` (Mailpit optional), automated Gmail Drafts creation (no send capability wired yet!), thread sync foundation, Settings Gmail connection UI. | Gmail OAuth failure/refresh failure tests, draft creation failure & retry tests, token encryption-at-rest test, verify no send scope invoked. |
| **Phase 6: Human Approval Firewall & Authorized Email Sending** | `ApprovalGuard`, canonical SHA-256 snapshot hashing, expiry/idempotency enforcement, `ExecutionService` (sole caller of `gmail_send`), Pause/Kill Switch, SSE real-time updates, polished **Approval Center UI** (approve/edit/reject/diffs/uncertainties), complete append-only Activity Log. | Unauthorized send bypass attempts, modified approval hash rejection, reused approval replay rejection, expired approval rejection, paused-automation enforcement, concurrent double-approve race test. |
| **Phase 7: Browser-Based Application Prep & Authorized Submission** | Hardened Playwright worker container, adapters for Greenhouse/Lever/Ashby + generic portal, Agent F (inspect → fill → flag unknowns → screenshot preview → wait), `application_answers` resolver UI, OTP/CAPTCHA handoff state, explicit **Batch Approval** (fixed visible manifest, per-item approval rows), duplicate lock enforcement, dry-run default mode. | Browser automation failure/timeout recovery, OTP/CAPTCHA handoff pause, unknown question blocks approval, duplicate application DB lock test, batch partial-reject test, unauthorized submit rejection. |
| **Phase 8: Tracking, Feedback, Notifications & Analytics** | Agent G (14-state lifecycle, Gmail reply classifier, follow-up recommendations & draft-only follow-ups), Agent H (feedback → reviewable `learned_preferences`), in-dashboard notifications + daily digest, Analytics dashboard (funnel, match accuracy, response rate, token usage/cost), Overview KPI completion. | Reply classification tests, follow-up cannot auto-send, Agent H never mutates verified profile facts, DB/worker failure graceful degradation, digest generation test. |
| **Phase 9: Comprehensive Testing, Security Audit & Deployment** | Full E2E suite (mock Gmail + local mock ATS portal), load/rate-limit checks, security review (OWASP, secret scan, container non-root, CSP/CORS, dependency audit), backup & restore drill execution, production Docker Compose + deployment docs + final tuning. | All 16 required test scenarios green, zero critical security findings, verified restore drill, clean fresh-start Docker Compose run. |

### 6.1 Required Test Scenarios Coverage Check
1. Incorrect job matching → Phase 3 (`tests/unit/test_matching_logic.py`)
2. Expired job listings → Phase 2 (`tests/integration/test_job_liveness.py`)
3. Duplicate opportunities → Phase 2 (`tests/unit/test_deduplication.py`)
4. Invalid recruiter contacts → Phase 4 (`tests/unit/test_contact_verification.py`)
5. Missing resume information → Phase 1 & 3 (`tests/unit/test_resume_parsing.py`)
6. Gmail OAuth failure → Phase 5 (`tests/integration/test_gmail_oauth.py`)
7. Draft creation failure → Phase 5 (`tests/integration/test_gmail_drafts.py`)
8. Unauthorized email sending → Phase 6 (`tests/security/test_hitl_email_firewall.py`)
9. Unauthorized application submission → Phase 7 (`tests/security/test_hitl_browser_firewall.py`)
10. Modified approvals → Phase 6 (`tests/security/test_approval_tampering.py`)
11. Reused approvals → Phase 6 (`tests/security/test_approval_replay.py`)
12. Expired approvals → Phase 6 (`tests/security/test_approval_expiry.py`)
13. Browser automation failure → Phase 7 (`tests/integration/test_browser_resilience.py`)
14. Prompt injection → Phase 3, 4 & 9 (`tests/security/test_prompt_injection.py`)
15. Duplicate application prevention → Phase 7 (`tests/integration/test_duplicate_applications.py`)
16. Database and background-worker failures → Phase 2, 8 & 9 (`tests/integration/test_worker_resilience.py`)

### 6.2 Environment Variables & External Credentials Blueprint

No credentials are needed to start Phase 1 (mocks work locally). Later phases plug in real credentials via `.env`:

- **Core / Security:** `APP_ENV`, `SECRET_KEY`, `ENCRYPTION_KEY` (Fernet 32-byte key), `FRONTEND_ORIGIN`, `DATABASE_URL`, `REDIS_URL`, `STORAGE_BACKEND`, `STORAGE_LOCAL_PATH` (or `S3_*` for MinIO/S3).
- **LLM (Tiered):** `LLM_MODE=mock|live`, `GEMINI_API_KEY`, `GEMINI_MODEL_PRIMARY` (Gemini Helium), `GEMINI_MODEL_LIGHT` (fast/low-token tier), `EMBEDDING_MODEL`, `EMBEDDING_DIM=768`.
- **Gmail (Phases 5–6):** `GMAIL_MODE=mock|sandbox|live`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI`, `GMAIL_TEST_ACCOUNT`.
- **Browser & Discovery:** `DISCOVERY_MODE=fixtures|live`, `BROWSER_SUBMIT_MODE=dry_run|live`, `APPROVAL_TTL_EMAIL_HOURS=24`, `APPROVAL_TTL_APP_HOURS=12`, `PLAYWRIGHT_HEADLESS=true`, `USER_AGENT`.
