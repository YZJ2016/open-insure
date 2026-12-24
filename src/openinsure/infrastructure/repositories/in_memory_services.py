"""In-memory repository implementations for the 11 service stores.

Mirrors the PostgreSQL repository contracts so ``storage_mode="memory"`` and
unit tests share the exact same persistence interface.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from openinsure.infrastructure.repository import BaseRepository


class InMemoryEntityRepository(BaseRepository):
    """Generic in-memory repository with soft delete and optimistic-version support."""

    def __init__(self) -> None:
        self._store: dict[str, dict[str, Any]] = {}
        self._deleted: set[str] = set()

    async def create(self, entity: dict[str, Any]) -> dict[str, Any]:
        now = datetime.now(UTC).isoformat()
        copy = dict(entity)
        eid = str(copy.get("id") or uuid4())
        copy["id"] = eid
        copy.setdefault("created_at", now)
        copy["updated_at"] = now
        copy["version"] = 1
        self._store[eid] = copy
        self._deleted.discard(eid)
        return dict(copy)

    async def get_by_id(self, entity_id: UUID | str) -> dict[str, Any] | None:
        eid = str(entity_id)
        if eid in self._deleted:
            return None
        item = self._store.get(eid)
        return dict(item) if item is not None else None

    async def list_all(
        self,
        filters: dict[str, Any] | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        filters = filters or {}
        items = [dict(v) for k, v in self._store.items() if k not in self._deleted]
        for key, expected in filters.items():
            if expected is None:
                continue
            items = [
                i
                for i in items
                if (
                    i.get(key, "").lower() == expected.lower()
                    if isinstance(expected, str) and isinstance(i.get(key), str)
                    else i.get(key) == expected
                )
            ]
        items.sort(key=lambda x: str(x.get("created_at", "")), reverse=True)
        return items[max(0, skip) : max(0, skip) + max(1, limit)]

    async def update(self, entity_id: UUID | str, updates: dict[str, Any]) -> dict[str, Any] | None:
        eid = str(entity_id)
        if eid in self._deleted or eid not in self._store:
            return None
        item = dict(self._store[eid])
        item.update({k: v for k, v in updates.items() if k != "id"})
        item["version"] = int(item.get("version", 1)) + 1
        item["updated_at"] = datetime.now(UTC).isoformat()
        self._store[eid] = item
        return dict(item)

    async def delete(self, entity_id: UUID | str) -> bool:
        eid = str(entity_id)
        if eid not in self._store or eid in self._deleted:
            return False
        self._deleted.add(eid)
        return True

    async def restore(self, entity_id: UUID | str) -> bool:
        eid = str(entity_id)
        if eid not in self._deleted:
            return False
        self._deleted.discard(eid)
        return True

    async def count(self, filters: dict[str, Any] | None = None) -> int:
        return len(await self.list_all(filters=filters, skip=0, limit=100000))


class InMemoryPartyRepository(InMemoryEntityRepository):
    async def find_by_tax_id(self, tax_id: str) -> dict[str, Any] | None:
        items = await self.list_all(filters={"tax_id": tax_id}, limit=1)
        return items[0] if items else None

    async def find_by_normalized_name(self, normalized_name: str) -> list[dict[str, Any]]:
        return await self.list_all(filters={"normalized_name": normalized_name.strip().lower()}, limit=50)


class InMemoryEscalationRepository(InMemoryEntityRepository):
    pass


class InMemoryWorkItemRepository(InMemoryEntityRepository):
    pass


class InMemoryPolicyTransactionRepository(InMemoryEntityRepository):
    pass


class InMemoryLearningSignalRepository(InMemoryEntityRepository):
    pass


class InMemoryRenewalQueueRepository(InMemoryEntityRepository):
    pass


class InMemoryGdprConsentRepository(InMemoryEntityRepository):
    pass


class InMemoryGdprErasureLogRepository(InMemoryEntityRepository):
    pass


class InMemoryDocumentRepository(InMemoryEntityRepository):
    pass


class InMemorySubrogationRepository(InMemoryEntityRepository):
    pass


class InMemoryWorkflowExecutionRepository(InMemoryEntityRepository):
    async def save_execution(self, execution_dict: dict[str, Any]) -> dict[str, Any]:
        eid = str(execution_dict.get("id") or uuid4())
        payload = {**execution_dict, "id": eid}
        if eid in self._store:
            updated = await self.update(eid, payload)
            return updated or payload
        return await self.create(payload)
