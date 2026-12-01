"""버전 되돌리기 규칙 (FR71). 순수 판단만 한다.

스냅샷은 `document_versions.snapshot`(JSON)이다. 키: title, summary, keywords, category_id, category_reason, body_markdown, original, locks.
`locks`·`category_reason` 이 없는 옛 스냅샷은 그 칸을 건드리지 않고 되돌린다.
본문(`body_markdown`)과 원본(`original`)은 그 칸을 모르는 쪽(AI 정리 등)이 만든 스냅샷에는 없다. 그 시점의 값은 **뒤쪽 스냅샷 가운데 가장
가까운 것**의 값이다(`fill_snapshots`). 되돌리기와 Yggdrasil 변경 목록(`commits._states`)이 이 규칙 하나를 함께 쓴다.
"""
from __future__ import annotations

from dataclasses import dataclass, field

UNCATEGORIZED_NOTE = "version.category_missing"
_FIELDS = (("title", "title"), ("summary", "summary"), ("keywords", "keywords"),
           ("category", "category_id"), ("body_markdown", "body_markdown"))


def original_of(doc: dict) -> dict | None:
    if not doc.get("content_hash"):
        return None
    return {"content_hash": doc["content_hash"], "original_name": doc.get("original_name"), "mime": doc.get("mime"),
            "size_bytes": doc.get("size_bytes")}


def fill_snapshots(snapshots: list[dict]) -> list[dict]:
    """오래된 것부터 정렬된 스냅샷에서, 본문·원본 칸이 없는 것을 뒤쪽 가장 가까운 값으로 채운 사본. 어디에도 없으면 칸을 넣지 않는다."""
    out = [dict(s) for s in snapshots]
    body, original, has_original = None, None, False
    for snap in reversed(out):
        if isinstance(snap.get("body_markdown"), str):
            body = snap["body_markdown"]
        elif body is not None:
            snap["body_markdown"] = body
        if "original" in snap:
            original, has_original = snap["original"], True
        elif has_original:
            snap["original"] = original
    return out


def snapshot_at(versions: list[dict], version_no: int) -> dict | None:
    """`version_no` 버전의 "실제" 스냅샷(본문·원본이 채워진 것). 없는 번호면 None."""
    rows = sorted(versions, key=lambda v: v["version_no"])
    for row, snap in zip(rows, fill_snapshots([r["snapshot"] for r in rows])):
        if row["version_no"] == version_no:
            return snap
    return None


def snapshot_of(doc: dict) -> dict:
    snap = {
        "title": doc.get("title"), "summary": doc.get("summary"), "keywords": list(doc.get("keywords") or []),
        "category_id": doc.get("category_id"), "category_reason": doc.get("category_reason"),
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
    original: dict | None = None  # 되돌릴 원본 파일 정보. None 이면 원본은 그대로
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
    if "category_reason" in snapshot:
        plan.fields["category_reason"] = snapshot["category_reason"]
    if isinstance(snapshot.get("body_markdown"), str):
        plan.body = snapshot["body_markdown"]
    wanted = snapshot.get("original")
    now_hash = (original_of(current) or {}).get("content_hash")
    if isinstance(wanted, dict) and wanted.get("content_hash") and wanted["content_hash"] != now_hash:
        plan.original = dict(wanted)
    target = {**now, **{k: v for k, v in plan.fields.items() if k in ("title", "summary", "keywords", "category_id")}}
    if plan.body is not None:
        target["body_markdown"] = plan.body
    plan.changed = changed_fields(now, target)
    if plan.original is not None:
        plan.changed.append("original")
    if "body_markdown" in plan.changed:
        plan.reindex_scope = "all"
    elif set(plan.changed) & {"title", "summary", "keywords"}:
        plan.reindex_scope = "meta"
    return plan
