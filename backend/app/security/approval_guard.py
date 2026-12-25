from __future__ import annotations

import hmac
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, ForbiddenError
from app.models.approval import Approval, IdempotencyKey
from app.models.user import User
from app.security.snapshots import compute_snapshot_hash
from app.services.audit_service import log_activity

# Private module-level sentinel preventing direct forgery of AuthorizedExecutionToken.
_GUARD_MINT_SECRET = object()


@dataclass(frozen=True)
class AuthorizedExecutionToken:
    """Opaque single-use token minted exclusively by ApprovalGuard after DB verification."""

    approval_id: str
    user_id: str
    action_type: str
    permission_scope: str
    entity_type: str
    entity_id: str
    snapshot_hash: str
    idempotency_key: str
    _mint_marker: object

    def is_authentic(self) -> bool:
        return self._mint_marker is _GUARD_MINT_SECRET


class ApprovalGuard:
    """Deterministic backend HITL Execution Firewall.

    Enforces ownership, pause switch, permission scope, single-use consumption,
    expiry, and exact SHA-256 snapshot integrity inside a database transaction.
    """

    @staticmethod
    def _ensure_aware(dt: datetime) -> datetime:
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)

    @classmethod
    def verify_and_consume(
        cls,
        db: Session,
        *,
        user: User,
        approval_id: str,
        expected_scope: str,
        client_snapshot_hash: str,
        live_snapshot: dict[str, Any],
        confirm: bool,
    ) -> AuthorizedExecutionToken:
        if not confirm:
            raise ForbiddenError("Explicit confirmation (confirm=true) is required to approve.")

        if user.automation_paused:
            log_activity(
                db,
                user_id=user.id,
                actor_type="system",
                actor_name="ApprovalGuard",
                event_type="approval_blocked_paused",
                entity_type="approval",
                entity_id=approval_id,
                approval_id=approval_id,
                severity="security",
                summary="Blocked approval execution because automation is paused.",
            )
            db.commit()
            raise ForbiddenError(
                "Automation is paused. Resume automation before executing approved actions."
            )

        stmt = select(Approval).where(Approval.id == approval_id)
        if db.bind is not None and db.bind.dialect.name == "postgresql":
            stmt = stmt.with_for_update()
        approval = db.scalar(stmt)

        if not approval:
            raise ConflictError("Approval record not found.")

        if approval.user_id != user.id:
            log_activity(
                db,
                user_id=user.id,
                actor_type="system",
                actor_name="ApprovalGuard",
                event_type="approval_unauthorized_user",
                entity_type="approval",
                entity_id=approval.id,
                severity="security",
                summary="Blocked cross-user approval execution attempt.",
            )
            db.commit()
            raise ForbiddenError("You are not authorized to approve this action.")

        if approval.permission_scope != expected_scope:
            raise ForbiddenError(
                f"Approval scope mismatch: expected '{expected_scope}', "
                f"got '{approval.permission_scope}'."
            )

        # Replay / already-used / rejected / invalidated guard
        if approval.status != "pending" or approval.consumed_at is not None:
            log_activity(
                db,
                user_id=user.id,
                actor_type="system",
                actor_name="ApprovalGuard",
                event_type="approval_replay_blocked",
                entity_type="approval",
                entity_id=approval.id,
                approval_id=approval.id,
                severity="security",
                summary=(f"Blocked reuse of non-pending approval (status='{approval.status}')."),
            )
            db.commit()
            raise ConflictError(f"Approval cannot be reused (current status: {approval.status}).")

        now = datetime.now(UTC)
        # Expiry guard
        if cls._ensure_aware(approval.expires_at) <= now:
            approval.status = "expired"
            log_activity(
                db,
                user_id=user.id,
                actor_type="system",
                actor_name="ApprovalGuard",
                event_type="approval_expired_blocked",
                entity_type="approval",
                entity_id=approval.id,
                approval_id=approval.id,
                severity="warning",
                summary="Blocked execution of expired approval.",
            )
            db.commit()
            raise ConflictError("Approval has expired. Request a fresh approval.")

        # Snapshot tampering / post-approval mutation guard (constant-time hash compare)
        live_hash = compute_snapshot_hash(live_snapshot)
        stored_matches_live = hmac.compare_digest(approval.snapshot_hash, live_hash)
        client_matches_stored = hmac.compare_digest(
            approval.snapshot_hash, (client_snapshot_hash or "").strip().lower()
        )
        if not stored_matches_live or not client_matches_stored:
            approval.status = "invalidated"
            log_activity(
                db,
                user_id=user.id,
                actor_type="system",
                actor_name="ApprovalGuard",
                event_type="approval_tamper_blocked",
                entity_type="approval",
                entity_id=approval.id,
                approval_id=approval.id,
                severity="security",
                summary=(
                    "Blocked execution due to snapshot hash mismatch "
                    "(target was modified or client hash differed)."
                ),
                details={
                    "stored_matches_live": stored_matches_live,
                    "client_matches_stored": client_matches_stored,
                },
            )
            db.commit()
            raise ConflictError(
                "Approval invalidated: action snapshot changed or echoed hash does not match."
            )

        # Atomic conditional consume (prevents concurrent double-approval on Postgres & SQLite!)
        result = db.execute(
            update(Approval)
            .where(
                Approval.id == approval.id,
                Approval.status == "pending",
                Approval.consumed_at.is_(None),
            )
            .values(
                status="executing",
                decided_at=now,
                consumed_at=now,
                version=approval.version + 1,
            )
        )
        if result.rowcount != 1:
            db.rollback()
            raise ConflictError("Approval was already consumed concurrently.")

        # Record idempotency key for once-only external execution.
        existing_idem = db.get(IdempotencyKey, approval.idempotency_key)
        if existing_idem:
            db.rollback()
            raise ConflictError("Idempotency key has already been used.")

        db.add(
            IdempotencyKey(
                key=approval.idempotency_key,
                user_id=user.id,
                operation=approval.action_type,
                request_hash=live_hash,
                status="in_progress",
                created_at=now,
                expires_at=now + timedelta(days=7),
            )
        )
        log_activity(
            db,
            user_id=user.id,
            actor_type="user",
            actor_name=user.email,
            event_type="approval_authorized",
            entity_type="approval",
            entity_id=approval.id,
            approval_id=approval.id,
            summary=f"Authorized exact snapshot for '{approval.title}'.",
            details={"snapshot_hash": live_hash, "scope": expected_scope},
        )
        db.commit()

        return AuthorizedExecutionToken(
            approval_id=approval.id,
            user_id=user.id,
            action_type=approval.action_type,
            permission_scope=expected_scope,
            entity_type=approval.entity_type,
            entity_id=approval.entity_id,
            snapshot_hash=live_hash,
            idempotency_key=approval.idempotency_key,
            _mint_marker=_GUARD_MINT_SECRET,
        )
