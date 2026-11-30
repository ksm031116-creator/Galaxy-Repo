"""휴지통 규칙(FR70, 설계 §5.4)."""
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta

TRASH_DAYS = 30


def purge_at(deleted_at: datetime) -> datetime:
    return deleted_at + timedelta(days=TRASH_DAYS)


@dataclass(frozen=True)
class RestoreCategory:
    category_id: int
    reason: str | None  # None | merged | ancestor | uncategorized
    changed: bool


def resolve_restore_category(original_id: int | None, categories: Mapping[int, Mapping],
                             uncategorized_id: int) -> RestoreCategory:
    """원래 카테고리가 살아 있으면 그대로, 합쳐졌으면 합쳐진 곳, 지워졌으면 가장 가까운 살아 있는 위 카테고리,
    그것도 없으면 미분류. categories[id] = {parent_id, deleted, merged_into_id}."""
    current, merged_seen, seen = original_id, False, set()
    while current is not None and current not in seen:
        seen.add(current)
        cat = categories.get(current)
        if cat is None:
            break
        if not cat["deleted"]:
            if current == original_id:
                return RestoreCategory(current, None, False)
            return RestoreCategory(current, "merged" if merged_seen else "ancestor", True)
        if cat.get("merged_into_id") is not None:
            merged_seen = True
            current = cat["merged_into_id"]
        else:
            current = cat["parent_id"]
    return RestoreCategory(uncategorized_id, "uncategorized", True)
