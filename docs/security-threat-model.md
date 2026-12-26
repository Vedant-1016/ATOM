# ATOM Security Threat Model & Audit Summary

## 1. Non-Negotiable Security Invariants
1. **No LLM can execute external side effects.** Agents A–H have zero access to `gmail_send` or `browser_submit`.
2. **Every external action passes `ApprovalGuard`.** Enforces ownership, global `automation_paused`, permission scope, single-use status, TTL expiry, constant-time SHA-256 snapshot verification (client echo + live DB state), atomic conditional consumption, and unique `idempotency_key`.
3. **Unforgeable execution token.** `ExecutionService` rejects any call lacking the module-private sentinel token minted inside `ApprovalGuard.verify_and_consume()`.
4. **Post-approval mutation invalidation.** Editing an `EmailDraft` or `ApplicationAnswer` increments `version` and flips linked `pending`/`approved` approvals to `invalidated`.
5. **Untrusted content isolation.** External JDs and webpages are wrapped in `<... untrusted="true">` delimiters (`prompt_guard.py`), screened for injection patterns, flagged `raw_injection_flag=true`, routed to `manual_review`, and never allowed to alter approval rules.
6. **Zero fabrication / zero secret leakage.** Agent A requires `confirm_apply=true`; Agent D verifies verbatim emails on official domains; Agent E refuses `UNVERIFIED` / `do_not_contact`; Agent F refuses unknown required answers & OTP/CAPTCHA gates; Agent H never alters verified profile facts. Structured JSON logs redact keys and bearer/API token patterns automatically.

## 2. Protections Against Key Threats
| Threat | Implemented Mitigation |
|---|---|
| SSRF / internal network probing | `url_policy.py` blocks non-HTTP(S), localhost, loopback, RFC1918, link-local/metadata (`169.254.169.254`), `.local`, and DNS-resolved private IPs. |
| Malicious PDF uploads | Magic-byte `%PDF-` check, MIME check, size cap (`10 MB`), UUID storage keys, path-traversal guard, safe text extraction without script execution. |
| Credential exposure | OAuth tokens Fernet-encrypted at rest (`oauth_credentials`); Gmail passwords never collected; `.env` gitignored; production refuses default `SECRET_KEY` or missing `ENCRYPTION_KEY`. |
| Duplicate applications | DB `UNIQUE(user_id, job_opening_id)` constraint + service pre-check. |
| Replay / concurrent double-approve | Conditional `UPDATE ... WHERE status='pending' AND consumed_at IS NULL` + `idempotency_keys` PK + `FOR UPDATE` on PostgreSQL. |
| Anti-bot / CAPTCHA bypass | Strictly prohibited; HTTP 401/403/429 and CAPTCHA markers mark items `unreachable` or `handoff_required=true`. |

## 3. Pre-Production Checklist (Before Going Live)
- Set strong random `SECRET_KEY` and `ENCRYPTION_KEY` in production environment.
- Change `OWNER_PASSWORD` and enable HTTPS (`COOKIE_SECURE=true`) behind a reverse proxy.
- Grant the Postgres app role no `UPDATE`/`DELETE` privileges on `activity_logs` for tamper-evident auditing.
- Test `GMAIL_MODE=sandbox` with a dedicated test Gmail account before enabling `GMAIL_MODE=live`.
- Run `npm audit` and review the 2 transitive frontend advisories reported during `npm install`.
