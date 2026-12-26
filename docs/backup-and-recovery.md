# ATOM Backup & Recovery Runbook

## What to Back Up
1. **PostgreSQL 16 + `pgvector` database:** All 28 tables, embeddings, append-only `activity_logs`, approvals, and encrypted OAuth credentials.
2. **Object storage (Cloudflare R2 / MinIO):** Uploaded resume PDFs and preview screenshots.
3. **Encryption keys (`ENCRYPTION_KEY`, `SECRET_KEY`):** Stored separately in your password manager/vault—**losing `ENCRYPTION_KEY` makes encrypted OAuth tokens unrecoverable**.

## Automated Daily Backup
```bash
./infra/scripts/backup_db.sh
```
For PostgreSQL, this runs `pg_dump -Fc` with timestamped output. Keep at least 30 days of encrypted off-site backups (e.g., separate Cloudflare R2 private prefix).

## Restore Procedure & Drill
```bash
./infra/scripts/restore_db.sh /path/to/atom_YYYYMMDD_HHMMSS.dump
```
After restoring:
1. Run `alembic current` to confirm migration head matches code.
2. Hit `GET /api/v1/health/ready`.
3. Verify row counts on `users`, `resumes`, `approvals`, and `activity_logs`.
4. Confirm a stored resume PDF downloads cleanly from Cloudflare R2 / storage.
