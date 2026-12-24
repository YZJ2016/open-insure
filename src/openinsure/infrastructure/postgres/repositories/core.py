"""Core insurance domain repositories backed by PostgreSQL (SQLAlchemy 2.x Async)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import select

from openinsure.infrastructure.postgres.models import (
    ActuarialReserveRow,
    BillingAccountRow,
    ClaimHistoryRow,
    ClaimRow,
    LossTriangleRow,
    MGAAuthorityRow,
    MGABordereauRow,
    PolicyHistoryRow,
    PolicyRow,
    ProductRow,
    RateAdequacyRow,
    ReinsuranceCessionRow,
    ReinsuranceRecoveryRow,
    ReinsuranceTreatyRow,
    RenewalRow,
    SubmissionRow,
)
from openinsure.infrastructure.postgres.repositories.base import (
    PostgresEntityRepository,
    parse_decimal,
    parse_dt,
)

if TYPE_CHECKING:
    from uuid import UUID

    from sqlalchemy.ext.asyncio import AsyncSession


class PostgresSubmissionRepository(PostgresEntityRepository):
    model_cls = SubmissionRow
    indexed_columns = ("submission_number", "status", "line_of_business", "product_id", "broker_id")

    def _extract_columns(self, entity: dict[str, Any]) -> dict[str, Any]:
        return {
            "submission_number": entity.get("submission_number"),
            "status": str(entity.get("status") or "received"),
            "line_of_business": str(entity.get("line_of_business") or entity.get("lob") or "cyber"),
            "product_id": entity.get("product_id"),
            "applicant_name": entity.get("applicant_name") or entity.get("company_name"),
            "broker_id": entity.get("broker_id"),
            "quoted_premium": parse_decimal(entity.get("quoted_premium")),
        }

    async def update_status(self, entity_id: UUID | str, new_status: str) -> dict[str, Any] | None:
        return await self.update(entity_id, {"status": new_status})


class PostgresPolicyRepository(PostgresEntityRepository):
    model_cls = PolicyRow
    indexed_columns = ("policy_number", "submission_id", "product_id", "status", "line_of_business")

    def _extract_columns(self, entity: dict[str, Any]) -> dict[str, Any]:
        return {
            "policy_number": entity.get("policy_number"),
            "submission_id": entity.get("submission_id"),
            "product_id": entity.get("product_id"),
            "policyholder_name": entity.get("policyholder_name") or entity.get("insured_name"),
            "status": str(entity.get("status") or "bound"),
            "line_of_business": str(entity.get("line_of_business") or entity.get("lob") or "cyber"),
            "effective_date": parse_dt(entity.get("effective_date")),
            "expiration_date": parse_dt(entity.get("expiration_date")),
            "total_premium": parse_decimal(entity.get("total_premium") or entity.get("premium")),
        }

    async def _after_write(self, session: AsyncSession, row: PolicyRow, *, is_create: bool) -> None:
        now = datetime.now(UTC)
        if not is_create:
            prev_stmt = (
                select(PolicyHistoryRow)
                .where(PolicyHistoryRow.policy_id == row.id, PolicyHistoryRow.valid_to.is_(None))
                .order_by(PolicyHistoryRow.history_id.desc())
                .limit(1)
            )
            prev = (await session.execute(prev_stmt)).scalar_one_or_none()
            if prev is not None:
                prev.valid_to = now

        session.add(
            PolicyHistoryRow(
                policy_id=row.id,
                version=row.version,
                data=dict(row.data or {}),
                valid_from=now,
                valid_to=None,
            )
        )
        await session.flush()

    async def get_by_id_as_of(self, policy_id: UUID | str, as_of: datetime | str) -> dict[str, Any] | None:
        """Return policy snapshot as of a specific UTC timestamp (temporal history)."""
        pid = str(policy_id)
        target_dt = parse_dt(as_of) or datetime.now(UTC)
        async with self._db.session() as sess:
            stmt = (
                select(PolicyHistoryRow)
                .where(
                    PolicyHistoryRow.policy_id == pid,
                    PolicyHistoryRow.valid_from <= target_dt,
                )
                .order_by(PolicyHistoryRow.valid_from.desc(), PolicyHistoryRow.history_id.desc())
                .limit(1)
            )
            snap = (await sess.execute(stmt)).scalar_one_or_none()
            if snap is None:
                return None
            if snap.valid_to is not None and snap.valid_to < target_dt:
                return None
            return dict(snap.data or {})


class PostgresClaimRepository(PostgresEntityRepository):
    model_cls = ClaimRow
    indexed_columns = ("claim_number", "policy_id", "status", "claim_type", "severity")

    def _extract_columns(self, entity: dict[str, Any]) -> dict[str, Any]:
        return {
            "claim_number": entity.get("claim_number"),
            "policy_id": entity.get("policy_id"),
            "status": str(entity.get("status") or "reported"),
            "claim_type": entity.get("claim_type"),
            "severity": entity.get("severity"),
        }

    async def _after_write(self, session: AsyncSession, row: ClaimRow, *, is_create: bool) -> None:
        now = datetime.now(UTC)
        if not is_create:
            prev_stmt = (
                select(ClaimHistoryRow)
                .where(ClaimHistoryRow.claim_id == row.id, ClaimHistoryRow.valid_to.is_(None))
                .order_by(ClaimHistoryRow.history_id.desc())
                .limit(1)
            )
            prev = (await session.execute(prev_stmt)).scalar_one_or_none()
            if prev is not None:
                prev.valid_to = now

        session.add(
            ClaimHistoryRow(
                claim_id=row.id,
                version=row.version,
                data=dict(row.data or {}),
                valid_from=now,
                valid_to=None,
            )
        )
        await session.flush()


class PostgresProductRepository(PostgresEntityRepository):
    model_cls = ProductRow
    indexed_columns = ("code", "line_of_business", "status")

    def _extract_columns(self, entity: dict[str, Any]) -> dict[str, Any]:
        ver = entity.get("version") or entity.get("product_version") or 1
        try:
            ver_int = int(ver)
        except (TypeError, ValueError):
            ver_int = 1
        return {
            "code": entity.get("code") or entity.get("product_code"),
            "name": entity.get("name"),
            "line_of_business": entity.get("line_of_business") or entity.get("lob"),
            "status": str(entity.get("status") or "active"),
            "product_version": max(1, ver_int),
            "effective_date": parse_dt(entity.get("effective_date")),
        }

    @property
    def relations(self) -> Any:
        from openinsure.infrastructure.postgres.repositories.product_relations import (
            PostgresProductRelationsRepository,
        )

        return PostgresProductRelationsRepository(self._db)

    async def get_effective_product(
        self, product_id_or_code: str, as_of: datetime | str | None = None
    ) -> dict[str, Any] | None:
        item = await self.get_by_id(product_id_or_code)
        if item is not None:
            return item
        matches = await self.list_all(filters={"code": product_id_or_code}, limit=10)
        if not matches:
            return None
        target_dt = parse_dt(as_of) if as_of else None
        if target_dt is None:
            return matches[0]
        eligible = [
            m for m in matches if (parse_dt(m.get("effective_date")) or datetime.min.replace(tzinfo=UTC)) <= target_dt
        ]
        return eligible[0] if eligible else matches[0]


class PostgresBillingRepository(PostgresEntityRepository):
    model_cls = BillingAccountRow
    indexed_columns = ("policy_id", "account_number", "status")

    def _extract_columns(self, entity: dict[str, Any]) -> dict[str, Any]:
        return {
            "policy_id": entity.get("policy_id"),
            "account_number": entity.get("account_number"),
            "status": str(entity.get("status") or "active"),
        }


class PostgresReinsuranceRepository(PostgresEntityRepository):
    model_cls = ReinsuranceTreatyRow
    indexed_columns = ("treaty_number", "status", "line_of_business")

    def _extract_columns(self, entity: dict[str, Any]) -> dict[str, Any]:
        return {
            "treaty_number": entity.get("treaty_number"),
            "status": str(entity.get("status") or "active"),
            "line_of_business": entity.get("line_of_business"),
        }


class PostgresCessionRepository(PostgresEntityRepository):
    model_cls = ReinsuranceCessionRow
    indexed_columns = ("treaty_id", "policy_id", "status")

    def _extract_columns(self, entity: dict[str, Any]) -> dict[str, Any]:
        return {
            "treaty_id": entity.get("treaty_id"),
            "policy_id": entity.get("policy_id"),
            "status": str(entity.get("status") or "active"),
        }


class PostgresRecoveryRepository(PostgresEntityRepository):
    model_cls = ReinsuranceRecoveryRow
    indexed_columns = ("treaty_id", "claim_id", "status")

    def _extract_columns(self, entity: dict[str, Any]) -> dict[str, Any]:
        return {
            "treaty_id": entity.get("treaty_id"),
            "claim_id": entity.get("claim_id"),
            "status": str(entity.get("status") or "pending"),
        }


class PostgresActuarialReserveRepository(PostgresEntityRepository):
    model_cls = ActuarialReserveRow
    indexed_columns = ("line_of_business",)

    def _extract_columns(self, entity: dict[str, Any]) -> dict[str, Any]:
        return {
            "line_of_business": entity.get("line_of_business"),
            "amount": parse_decimal(entity.get("amount") or entity.get("reserve_amount")),
        }


class PostgresTriangleRepository(PostgresEntityRepository):
    model_cls = LossTriangleRow
    indexed_columns = ("line_of_business", "triangle_type")

    def _extract_columns(self, entity: dict[str, Any]) -> dict[str, Any]:
        return {
            "line_of_business": entity.get("line_of_business"),
            "triangle_type": entity.get("triangle_type"),
        }


class PostgresRateAdequacyRepository(PostgresEntityRepository):
    model_cls = RateAdequacyRow
    indexed_columns = ("line_of_business", "product_id")

    def _extract_columns(self, entity: dict[str, Any]) -> dict[str, Any]:
        return {
            "line_of_business": entity.get("line_of_business"),
            "product_id": entity.get("product_id"),
        }


class PostgresRenewalRepository(PostgresEntityRepository):
    model_cls = RenewalRow
    indexed_columns = ("policy_id", "status")

    def _extract_columns(self, entity: dict[str, Any]) -> dict[str, Any]:
        return {
            "policy_id": entity.get("policy_id"),
            "status": str(entity.get("status") or "pending"),
        }


class PostgresMGAAuthorityRepository(PostgresEntityRepository):
    model_cls = MGAAuthorityRow
    indexed_columns = ("mga_id", "status")

    def _extract_columns(self, entity: dict[str, Any]) -> dict[str, Any]:
        return {
            "mga_id": entity.get("mga_id"),
            "status": str(entity.get("status") or "active"),
        }


class PostgresMGABordereauRepository(PostgresEntityRepository):
    model_cls = MGABordereauRow
    indexed_columns = ("mga_id", "period", "status")

    def _extract_columns(self, entity: dict[str, Any]) -> dict[str, Any]:
        return {
            "mga_id": entity.get("mga_id"),
            "period": entity.get("period"),
            "status": str(entity.get("status") or "submitted"),
        }
