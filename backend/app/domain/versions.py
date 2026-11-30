"""버전 되돌리기 규칙 (FR71). 순수 판단만 한다.

스냅샷은 `document_versions.snapshot`(JSON)이다. 키: title, summary, keywords, category_id, body_markdown, locks.
`locks` 가 없는 옛 스냅샷은 잠금을 건드리지 않고 되돌린다.
"""
from __future__ import annotations

from dataclasses import dataclass, field

UNCATEGORIZED_NOTE = "version.category_missing"
_FIELDS = (("title", "title"), ("summary", "summary"), ("keywords", "keywords"),
           ("category", "category_id"), ("body_markdown", "body_markdown"))


def snapshot_of(doc: dict) -> dict:
    snap = {
        "title": doc.get("title"), "summary": doc.get("summary"), "keywords": list(doc.get("keywords") or []),
        "category_id": doc.get("category_id"),
        "locks": {"title": bool(doc.get("title_locked")), "summary": bool(doc.get("summary_locked")),
                  "category": bool(doc.get("category_locked"))},
    }
    if "markdown" in doc:  # 본문을 모르는 쪽(AI 정리)이 만든 스냅샷에는 본문 칸을 넣지 않는다
        snap["body_markdown"] = doc["markdown"] or ""
    return snap


def changed_fields(old: dict, new: dict) -> list[str]:
    """두 스냅샷에서 값이 다른 항목 이름. 한쪽에 키가 없으면 비교하지 않는다."""
    return [name for name, key in _FIELDS if key in old and key in new and old[key] != new[key]]


@dataclass
class RestorePlan:
    fields: dict = field(default_factory=dict)  # documents.update 에 넘길 값
    body: str | None = None  # None 이면 본문은 그대로
    changed: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    reindex_scope: str | None = None


def plan_restore(snapshot: dict, current: dict, *, category_exists: bool, uncategorized_id: int | None) -> RestorePlan:
    plan = RestorePlan()
    now = snapshot_of(current)
    for name in ("title", "summary"):
        if name in snapshot:
            plan.fields[name] = snapshot[name]
    if "keywords" in snapshot:
        plan.fields["keywords"] = [str(k) for k in snapshot["keywords"] or []]
    if "category_id" in snapshot:
        cat = snapshot["category_id"]
        if cat is None or not category_exists:
            if cat is not None:
                plan.notes.append(UNCATEGORIZED_NOTE)
            cat = uncategorized_id
        plan.fields["category_id"] = cat
    locks = snapshot.get("locks")
    if isinstance(locks, dict):
        for name in ("title", "summary", "category"):
            if name in locks:
                plan.fields[f"{name}_locked"] = bool(locks[name])
    if isinstance(snapshot.get("body_markdown"), str):
        plan.body = snapshot["body_markdown"]
    target = {**now, **{k: v for k, v in plan.fields.items() if k in ("title", "summary", "keywords", "category_id")}}
    if plan.body is not None:
        target["body_markdown"] = plan.body
    plan.changed = changed_fields(now, target)
    if "body_markdown" in plan.changed:
        plan.reindex_scope = "all"
    elif set(plan.changed) & {"title", "summary", "keywords"}:
        plan.reindex_scope = "meta"
    return plan
