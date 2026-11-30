"""AI 작업 묶음 되돌리기 규칙 (FR72, 설계 §10.4). 순수 판단만 한다.

항목마다 "지금 값이 AI가 쓴 값(after)이고 잠기지 않았을 때만" 이전 값(before)으로 되돌린다.
그사이 사람이 고쳤거나 잠근 칸은 건드리지 않고 skipped 로 알려 준다.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

NOTE_CATEGORY_MISSING = "change_set.category_missing"
_LOCK = {"title": "title_locked", "summary": "summary_locked", "category_id": "category_locked",
         "category_reason": "category_locked"}
_ORDER = ("title", "summary", "keywords", "category_id", "category_reason")


@dataclass
class RevertPlan:
    doc_changes: dict[int, dict] = field(default_factory=dict)
    category_ops: list[tuple] = field(default_factory=list)  # ("rename", id, 이름) | ("unmerge", id, None)
    skipped: list[dict] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _skip(plan: RevertPlan, it: dict, reason: str) -> None:
    plan.skipped.append({"target_type": it["target_type"], "target_id": it["target_id"], "field": it["field"],
                         "reason": reason})


def plan_revert(items: list[dict], docs: dict[int, dict], categories: dict[int, dict], *,
                category_exists: Callable[[int], bool], uncategorized_id: int | None) -> RevertPlan:
    plan = RevertPlan()
    doc_items = [i for i in items if i["target_type"] == "document"]
    doc_items.sort(key=lambda i: _ORDER.index(i["field"]) if i["field"] in _ORDER else len(_ORDER))
    category_skipped: set[int] = set()
    for it in doc_items:
        name, doc = it["field"], docs.get(it["target_id"])
        if name not in _ORDER:
            _skip(plan, it, "unsupported")
        elif doc is None:
            _skip(plan, it, "unavailable")
        elif doc.get(_LOCK.get(name, ""), False):
            _skip(plan, it, "locked")
            category_skipped.add(it["target_id"]) if name == "category_id" else None
        elif (list(doc.get(name) or []) != list(it["after"] or []) if name == "keywords" else doc.get(name) != it["after"]) \
                or (name == "category_reason" and it["target_id"] in category_skipped):
            _skip(plan, it, "changed")
            category_skipped.add(it["target_id"]) if name == "category_id" else None
        else:
            value = it["before"]
            if name == "category_id" and (value is None or not category_exists(value)):
                if value is not None:
                    plan.notes.append(NOTE_CATEGORY_MISSING)
                value = uncategorized_id
            plan.doc_changes.setdefault(it["target_id"], {})[name] = value
    for it in (i for i in items if i["target_type"] == "category"):
        cat = categories.get(it["target_id"])
        if it["field"] == "created":
            _skip(plan, it, "kept")
        elif cat is None:
            _skip(plan, it, "unavailable")
        elif it["field"] == "name" and cat.get("name") == it["after"]:
            plan.category_ops.append(("rename", it["target_id"], it["before"]))
        elif it["field"] == "merged_into_id" and cat.get("merged_into_id") == it["after"]:
            plan.category_ops.append(("unmerge", it["target_id"], None))
        elif it["field"] in ("name", "merged_into_id"):
            _skip(plan, it, "changed")
        else:
            _skip(plan, it, "unsupported")
    return plan
