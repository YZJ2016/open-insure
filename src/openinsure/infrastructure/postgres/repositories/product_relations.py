"""PostgreSQL normalized product relations repository."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import delete, func, select

from openinsure.infrastructure.postgres.models import ProductRelationRow
from openinsure.infrastructure.postgres.repositories.base import normalize_json_dict, parse_dt

if TYPE_CHECKING:
    from openinsure.infrastructure.postgres.database import PostgresDatabaseAdapter


class PostgresProductRelationsRepository:
    """PostgreSQL equivalent of ``ProductRelationsRepository``."""

    def __init__(self, db: PostgresDatabaseAdapter) -> None:
        self._db = db

    async def sync_from_product(self, product_id: str, product: dict[str, Any]) -> dict[str, int]:
        """Extract normalized relations from a product document into ``product_relations``."""
        pid = str(product_id)
        eff = parse_dt(product.get("effective_date"))
        counts: dict[str, int] = {}

        relation_map: list[tuple[str, Any]] = [
            ("coverage", product.get("coverages", [])),
            ("rating_factor", product.get("rating_factors", [])),
            ("appetite_rule", product.get("appetite_rules", [])),
            ("authority_limit", product.get("authority_limits", [])),
            ("territory", product.get("territories", [])),
            ("form", product.get("forms", [])),
            ("pricing", product.get("pricing", {})),
        ]

        async with self._db.session() as sess:
            await sess.execute(delete(ProductRelationRow).where(ProductRelationRow.product_id == pid))
            for rel_type, raw_items in relation_map:
                items: list[dict[str, Any]]
                if isinstance(raw_items, list):
                    items = [i if isinstance(i, dict) else {"value": i} for i in raw_items]
                elif isinstance(raw_items, dict) and raw_items:
                    items = [{"key": k, "value": v} for k, v in raw_items.items()]
                else:
                    items = []

                for idx, item in enumerate(items):
                    key = str(item.get("code") or item.get("name") or item.get("key") or idx)
                    sess.add(
                        ProductRelationRow(
                            product_id=pid,
                            relation_type=rel_type,
                            relation_key=key,
                            version=1,
                            effective_date=eff,
                            payload=normalize_json_dict(item),
                        )
                    )
                counts[rel_type] = len(items)
            await sess.flush()
        return counts

    async def _get_by_type(self, product_id: str, relation_type: str) -> list[dict[str, Any]]:
        async with self._db.session() as sess:
            stmt = (
                select(ProductRelationRow)
                .where(
                    ProductRelationRow.product_id == str(product_id),
                    ProductRelationRow.relation_type == relation_type,
                )
                .order_by(ProductRelationRow.id.asc())
            )
            rows = (await sess.execute(stmt)).scalars().all()
            return [dict(r.payload) for r in rows]

    async def get_coverages(self, product_id: str) -> list[dict[str, Any]]:
        return await self._get_by_type(product_id, "coverage")

    async def get_rating_factors(self, product_id: str) -> list[dict[str, Any]]:
        return await self._get_by_type(product_id, "rating_factor")

    async def get_rating_factor_tables(self, product_id: str) -> dict[str, Any]:
        factors = await self.get_rating_factors(product_id)
        tables: dict[str, Any] = {}
        for f in factors:
            name = str(f.get("name") or f.get("factor_name") or f.get("key") or "default")
            tables[name] = f
        return tables

    async def get_appetite_rules(self, product_id: str) -> list[dict[str, Any]]:
        return await self._get_by_type(product_id, "appetite_rule")

    async def get_authority_limits(self, product_id: str) -> list[dict[str, Any]]:
        return await self._get_by_type(product_id, "authority_limit")

    async def get_territories(self, product_id: str) -> list[dict[str, Any]]:
        return await self._get_by_type(product_id, "territory")

    async def get_forms(self, product_id: str) -> list[dict[str, Any]]:
        return await self._get_by_type(product_id, "form")

    async def get_pricing(self, product_id: str) -> dict[str, Any]:
        items = await self._get_by_type(product_id, "pricing")
        return {str(i.get("key", idx)): i.get("value", i) for idx, i in enumerate(items)}

    async def get_rating_factors_flat(self, product_id: str) -> list[dict[str, Any]]:
        return await self.get_rating_factors(product_id)

    async def get_rating_factors_as_of(self, product_id: str, as_of: datetime | str) -> list[dict[str, Any]]:
        target_dt = parse_dt(as_of) or datetime.now(UTC)
        async with self._db.session() as sess:
            stmt = (
                select(ProductRelationRow)
                .where(
                    ProductRelationRow.product_id == str(product_id),
                    ProductRelationRow.relation_type == "rating_factor",
                )
                .order_by(ProductRelationRow.version.desc(), ProductRelationRow.id.asc())
            )
            rows = (await sess.execute(stmt)).scalars().all()
            out: list[dict[str, Any]] = []
            for r in rows:
                if r.effective_date and r.effective_date > target_dt:
                    continue
                if r.expiration_date and r.expiration_date < target_dt:
                    continue
                out.append(dict(r.payload))
            return out

    async def version_rating_factor(
        self,
        product_id: str,
        factor_key: str,
        new_payload: dict[str, Any],
        effective_date: datetime | str | None = None,
    ) -> dict[str, Any]:
        eff = parse_dt(effective_date) or datetime.now(UTC)
        async with self._db.session() as sess:
            stmt = (
                select(ProductRelationRow)
                .where(
                    ProductRelationRow.product_id == str(product_id),
                    ProductRelationRow.relation_type == "rating_factor",
                    ProductRelationRow.relation_key == factor_key,
                )
                .order_by(ProductRelationRow.version.desc())
                .limit(1)
            )
            prev = (await sess.execute(stmt)).scalar_one_or_none()
            next_ver = (prev.version + 1) if prev is not None else 1
            if prev is not None and prev.expiration_date is None:
                prev.expiration_date = eff

            row = ProductRelationRow(
                product_id=str(product_id),
                relation_type="rating_factor",
                relation_key=factor_key,
                version=next_ver,
                effective_date=eff,
                payload=normalize_json_dict(new_payload),
            )
            sess.add(row)
            await sess.flush()
            return {"version": next_ver, "factor_key": factor_key, "payload": dict(row.payload)}

    async def check_appetite(self, product_id: str, industry: str | None = None) -> dict[str, Any]:
        rules = await self.get_appetite_rules(product_id)
        if not rules or not industry:
            return {"eligible": True, "matched_rules": rules}
        ind_lower = industry.lower()
        for rule in rules:
            excluded = [str(x).lower() for x in rule.get("excluded_industries", [])]
            if ind_lower in excluded:
                return {"eligible": False, "reason": f"Industry '{industry}' is excluded", "matched_rule": rule}
        return {"eligible": True, "matched_rules": rules}

    async def get_relation_counts(self, product_id: str) -> dict[str, int]:
        async with self._db.session() as sess:
            stmt = (
                select(ProductRelationRow.relation_type, func.count())
                .where(ProductRelationRow.product_id == str(product_id))
                .group_by(ProductRelationRow.relation_type)
            )
            rows = (await sess.execute(stmt)).all()
            return {str(rel_type): int(cnt) for rel_type, cnt in rows}
