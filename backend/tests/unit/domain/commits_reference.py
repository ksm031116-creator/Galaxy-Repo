"""고치기 전(2026-12-01, ddafa02)의 `app.domain.commits.build_commits` 를 그대로 옮긴 기준 구현.

번호(id)·순서·종류·줄 수가 새 구현(지문만으로 계산)과 글자까지 같은지 견주는 데만 쓴다. 고치지 않는다.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from app.domain.code_files import language_for, unfence
from app.domain.text_diff import count_changes, split_lines
from app.domain.versions import fill_snapshots, original_of

ID_LENGTH = 7
_FIELD_ORDER = ("title", "summary", "keywords", "category", "body_markdown", "original")
_ACTIONS = {
    "document.updated": "edited", "document.analyzed": "analyzed", "document.version_restored": "restored",
    "document.revision_uploaded": "revision_uploaded", "change_set.reverted": "reverted",
}
_SAME_MOMENT_SECONDS = 0.001


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _iso(value: datetime) -> str:
    return _utc(value).strftime("%Y-%m-%dT%H:%M:%SZ")


def _body_hash(body: str | None) -> str | None:
    return hashlib.sha256(body.encode("utf-8")).hexdigest() if body is not None else None


def _canonical(state: dict) -> str:
    original = state["original"]
    return json.dumps({
        "title": state["title"], "summary": state["summary"], "keywords": list(state["keywords"] or []),
        "category_id": state["category_id"], "body": _body_hash(state["body"]),
        "original": original["content_hash"] if original else None,
    }, ensure_ascii=False, sort_keys=True)


def _states(doc: dict, versions: list[dict]) -> list[dict]:
    filled = fill_snapshots([v["snapshot"] for v in versions])
    states: list[dict] = []
    for snap in filled:
        states.append({"title": snap.get("title"), "summary": snap.get("summary"),
                       "keywords": list(snap.get("keywords") or []), "category_id": snap.get("category_id"),
                       "body": snap["body_markdown"] if isinstance(snap.get("body_markdown"), str) else doc.get("markdown"),
                       "original": snap["original"] if "original" in snap else original_of(doc)})
    states.append({"title": doc.get("title"), "summary": doc.get("summary"),
                   "keywords": list(doc.get("keywords") or []), "category_id": doc.get("category_id"),
                   "body": doc.get("markdown"), "original": original_of(doc)})
    return states


def _changed(old: dict, new: dict) -> list[str]:
    out = []
    for name in _FIELD_ORDER:
        if name == "category":
            differs = old["category_id"] != new["category_id"]
        elif name == "body_markdown":
            differs = (old["body"] or "") != (new["body"] or "")
        elif name == "original":
            differs = (old["original"] or {}).get("content_hash") != (new["original"] or {}).get("content_hash")
        else:
            differs = old[name] != new[name]
        if differs:
            out.append(name)
    return out


def _relevant(entry: dict, doc_id: int) -> bool:
    if entry["action"] == "change_set.reverted":
        return doc_id in ((entry.get("detail") or {}).get("documents") or [])
    return entry["action"] in _ACTIONS and entry.get("target_id") == doc_id


def _classify(row: dict, entries: list[dict], used: set[int]) -> str:
    at = _utc(row["created_at"])
    for i, e in enumerate(entries):
        if i not in used and abs((_utc(e["at"]) - at).total_seconds()) <= _SAME_MOMENT_SECONDS:
            used.add(i)
            return _ACTIONS[e["action"]]
    return "analyzed" if row.get("change_set_id") is not None or row["changed_by_kind"] == "ai" else "edited"


def _prefix_length(full_ids: list[str]) -> int:
    length = ID_LENGTH
    while length < 64 and len({i[:length] for i in full_ids}) < len(full_ids):
        length += 1
    return length


def _language(doc: dict, state: dict) -> str | None:
    if doc.get("kind") not in ("file", "paper"):
        return None
    return language_for((state["original"] or {}).get("original_name"))


def _texts(old_body: str | None, old_language: str | None, new_body: str | None, new_language: str | None,
           *, has_old: bool) -> tuple[str | None, str | None]:
    """견줄 두 글. 코드 파일이고 두 쪽 모두 코드 울타리 하나면 울타리를 벗긴 코드끼리 견준다.

    그래야 줄 수와 줄 번호가 실제 파일과 같다. 한쪽이라도 그 모양이 아니면(사람이 글을 덧붙였거나 코드 파일이
    아니면) 본문 그대로 견준다.
    """
    new_code = unfence(new_body) if new_language else None
    if new_code is None:
        return old_body, new_body
    if not has_old:
        return old_body, new_code
    old_code = unfence(old_body) if old_language else None
    if old_code is None:
        return old_body, new_body
    return old_code, new_code


def diff_texts(old: dict | None, new: dict) -> tuple[str | None, str | None]:
    """(옛 글, 새 글). `old`·`new` 는 `build_commits` 가 만든 변경이고, 처음 넣은 변경은 `old` 가 None 이다."""
    return _texts(old["state"]["body"] if old else None, old["document_language"] if old else None,
                  new["state"]["body"], new["document_language"], has_old=old is not None)


def _marked(real_at: str, mark: dict | None) -> dict:
    mark = mark or {}
    when = mark.get("authored_at")
    return {"at": _iso(when) if when else real_at, "recorded_at": real_at if when else None,
            "note": mark.get("note")}


def build_commits(doc: dict, versions: list[dict], audit: list[dict], marks: dict | None = None) -> list[dict]:
    """오래된 것부터. 항목마다 API 의 Commit 필드와, 차이 보기에 쓸 `state`(본문 포함)를 담는다."""
    marks = marks or {}
    versions = sorted(versions, key=lambda v: v["version_no"])
    states = _states(doc, versions)
    entries = sorted((e for e in audit if _relevant(e, doc["id"])), key=lambda e: _utc(e["at"]))
    used: set[int] = set()
    full_ids, parent = [], ""
    for state in states:
        parent = hashlib.sha256((parent + _canonical(state)).encode("utf-8")).hexdigest()
        full_ids.append(parent)
    length = _prefix_length(full_ids)
    created = next((e for e in audit if e["action"] == "document.created" and e.get("target_id") == doc["id"]), None)
    uploader = doc.get("uploader") or {}
    commits: list[dict] = []
    languages = [_language(doc, state) for state in states]
    for k, state in enumerate(states):
        if k == 0:
            actor = ({"kind": created["actor_kind"], "login_id": created.get("actor_login_id")} if created
                     else {"kind": "user", "login_id": uploader.get("login_id")})
            text = _texts(None, None, state["body"], languages[0], has_old=False)[1]
            added, removed = (len(split_lines(text)), 0) if text else (0, 0)
            view = {**_marked(_iso(doc["created_at"]), marks.get(0)), "actor": actor, "action": "created", "fields": [],
                    "version_no": None, "added_lines": added, "removed_lines": removed}
        else:
            row = versions[k - 1]
            prev = states[k - 1]
            fields = _changed(prev, state)
            before, after = _texts(prev["body"], languages[k - 1], state["body"], languages[k], has_old=True)
            added, removed = count_changes(before or "", after or "") if "body_markdown" in fields else (0, 0)
            view = {**_marked(_iso(row["created_at"]), marks.get(row["version_no"])),
                    "actor": {"kind": row["changed_by_kind"], "login_id": row.get("changed_by_login")},
                    "action": _classify(row, entries, used), "fields": fields, "version_no": row["version_no"],
                    "added_lines": added, "removed_lines": removed}
        original = state["original"]
        commits.append({
            "id": full_ids[k][:length], "document_id": doc["id"], "document_title": doc.get("title"), "seq": k + 1,
            "is_head": k == len(states) - 1, **view,
            "restore_version_no": versions[k]["version_no"] if k < len(versions) else None,
            "document_language": languages[k],
            "has_original": doc.get("kind") in ("file", "paper") and original is not None,
            "state": state,
        })
    return commits
