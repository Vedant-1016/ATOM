# Phase 2 Report — Job Discovery & Company Monitoring

**Repository:** `https://github.com/Vedant-1016/ATOM`
**Status:** Complete & Verified — Awaiting review before starting Phase 3.

## 1. Completed Work
- **SSRF & URL Policy Guard (`app/security/url_policy.py`):** Blocks non-HTTP(S) schemes, `localhost`, loopback, RFC1918 private IPs, link-local / cloud metadata (`169.254.169.254`), `.local`, and DNS-resolved internal targets.
- **Prompt Injection Guard (`app/security/prompt_guard.py`):** Detects injection phrases in untrusted external JDs, logs `prompt_injection_flagged` security events, and isolates external text with escaped delimiters.
- **Normalization & Deduplication (`app/services/deduplication.py`):** Canonicalizes URLs (strips UTM/tracking params & fragments), computes cross-source `canonical_hash`, strips HTML/scripts safely, infers `work_mode` / `job_type`, and extracts skill tags.
- **Active-Link Liveness Checker (`app/services/liveness.py`):** Detects expired deadlines, HTTP 404/410, and closure markers; marks 401/403/429 and CAPTCHA gates as `unreachable` without bypassing access controls.
- **ATS & Job Source Adapters (`app/integrations/ats/`):**
  - `GreenhouseAdapter` (official Board JSON API)
  - `LeverAdapter` (official Postings JSON API)
  - `AshbyAdapter` (official Job Board API)
  - `generic_html.py` (polite public-page extractor refusing 403/429/CAPTCHA gates)
  - `fixtures.py` (safe offline dev/CI dataset with intentional cross-source duplicate, expired listing, and prompt-injection JD)
- **Agent B — Job Discovery Agent (`app/agents/discovery_agent.py`):** Runs Mode 1 (`company_first`), Mode 2 (`role_first`), or `both` simultaneously; enforces `automation_paused` kill switch; embeds openings (768-dim); records `AgentRun` + `ActivityLog`.
- **Celery + Beat Workers (`app/workers/`):** Open-source Celery app with dedicated queues (`discovery`, `llm`, `email`, `browser`), scheduled discovery & liveness sweeps, and pause-aware worker helpers.
- **API Endpoints:** Companies & Watchlist CRUD + `check-now`, Job Preferences (Mode 2 + scoring weights sum validation), `POST /discovery/run`, `GET /jobs` (search & filters), `POST /jobs/{id}/verify-active`, `PATCH /jobs/{id}/status`.
- **Frontend UI:** Live **Company Watchlist & Role Preferences** (`/watchlist`) and **Opportunities** (`/opportunities`) pages with Mode 1 / Mode 2 / Both triggers, filters, liveness verification, and prompt-injection alert badges.

## 2. Verification Results
- Verified via `ruff check app tests`, `pytest -v` (Phase 1 + Phase 2 suite), and Next.js `npm run typecheck && npm run build`. Exact counts reported in the assistant summary.

## 3. Known Notes
- Live ATS polling uses `DISCOVERY_MODE=live`; default remains `DISCOVERY_MODE=fixtures` so dev/CI stays offline and reproducible.
- Celery Beat requires Redis when running scheduled background jobs (configured in `docker-compose.yml`).

## 4. Next Step — Phase 3
After your review and approval, Phase 3 will implement **Agent C (Job Intelligence & Matching)**:
- Deterministic eligibility gates + `pgvector`/cosine semantic similarity + LLM reasoning
- Configurable 30/25/15/15/10/5 scoring model per track
- Match explanation, missing skills, eligibility concerns, recommended resume, confidence & uncertainty notes
- Enriched Opportunities UI with match breakdown drawer & user override controls
