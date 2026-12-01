"""자료 하나의 변경(커밋) 목록 만들기 (Yggdrasil Diff §2). 순수 판단만 한다.

`document_versions` 의 행 V[0..n-1] 은 "변경 k+1 이 일어나기 직전의 모습"이다. 그래서
- 상태 S[k] = V[k] 의 스냅샷(k < n), S[n] = 지금 모습.
- 커밋 0 = 처음 넣음(created, S[0]). 커밋 k(k >= 1) = 변경 k, 상태 S[k], 누가·언제·`version_no` 는 V[k-1] 에서 온다.
- 본문이나 원본 칸이 없는 스냅샷(AI 정리는 본문을 모르고, 원본은 새 버전을 올릴 때만 적는다)은 뒤쪽에서 가장 가까운
  값을 이어받는다. 본문과 원본은 그런 변경이 일어날 때만 스냅샷에 적히기 때문에 이렇게 하면 그 시점의 값이 된다.
- 커밋 번호 = sha256(앞 커밋의 전체 번호 + 그 시점 상태)의 앞 7글자. 한 자료 안에서 겹치면 모두 더 길게 보여 준다.
- 가져온 이력(FR114): `marks`(version_no -> {authored_at, note}; 처음 넣은 변경은 0)가 있으면 `at` 을 `authored_at` 으로 바꿔
  보여 주고 실제 시각은 `recorded_at` 에 둔다. 번호·순서(`seq`)·종류 맞춤은 모두 실제 시각과 내용만으로 정한다.
- 변경의 종류는 같은 묶음에서 쓰인 변경 로그(같은 시각)로 알아낸다. 로그가 없으면 변경 묶음이 있거나 AI가 한 것은 analyzed,
  아니면 edited 로 본다.
- 규모(자료 1,250개·변경 2,700개)를 위해 목록은 **본문 글 없이 본문 지문만으로** 만든다(`plan_commits`). 번호에 넣는 본문
  값이 원래 `sha256(본문 글의 UTF-8)` 이고, 객체 저장소의 지문(`body_hash`)과 `document_texts.body_hash` 도 같은 값이라
  번호가 바뀌지 않는다. 더해진·지워진 줄 수는 `line_key`(옛 지문, 새 지문, 코드 울타리를 벗기는가)로 한 번 세어
  저장해 두고 다시 쓴다(`count_lines`, `apply_line_counts`).
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from app.domain.code_files import language_for, unfence
from app.domain.text_diff import count_changes, split_lines
from app.domain.versions import fill_snapshots, original_of

ID_LENGTH = 7
EMPTY_HASH = hashlib.sha256(b"").hexdigest()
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
        "category_id": state["category_id"], "body": state["body_hash"],
        "original": original["content_hash"] if original else None,
    }, ensure_ascii=False, sort_keys=True)


def _snapshot_hash(snap: dict) -> str | None:
    """스냅샷의 본문 지문. 저장된 모양(`body_hash`)이든 예전 모양(본문 글)이든 받는다. 본문 칸이 없으면 None."""
    if isinstance(snap.get("body_hash"), str):
        return snap["body_hash"]
    return _body_hash(snap["body_markdown"]) if isinstance(snap.get("body_markdown"), str) else None


def _doc_hash(doc: dict) -> str | None:
    return doc["body_hash"] if "body_hash" in doc else _body_hash(doc.get("markdown"))


def _states(doc: dict, versions: list[dict]) -> list[dict]:
    # 빈 본문 칸 채우기는 `fill_snapshots` 규칙 하나를 그대로 쓴다: 본문 글 자리에 지문을 넣어 채운 뒤 다시 읽는다.
    marked = []
    for v in versions:
        snap = {k: x for k, x in v["snapshot"].items() if k not in ("body_markdown", "body_hash")}
        digest = _snapshot_hash(v["snapshot"])
        if digest is not None:
            snap["body_markdown"] = digest
        marked.append(snap)
    current = _doc_hash(doc)
    states: list[dict] = []
    for snap in fill_snapshots(marked):
        states.append({"title": snap.get("title"), "summary": snap.get("summary"),
                       "keywords": list(snap.get("keywords") or []), "category_id": snap.get("category_id"),
                       "body_hash": snap["body_markdown"] if isinstance(snap.get("body_markdown"), str) else current,
                       "original": snap["original"] if "original" in snap else original_of(doc)})
    states.append({"title": doc.get("title"), "summary": doc.get("summary"),
                   "keywords": list(doc.get("keywords") or []), "category_id": doc.get("category_id"),
                   "body_hash": current, "original": original_of(doc)})
    return states


def _norm(digest: str | None) -> str:
    """본문이 없으면(None) 빈 글과 같게 본다. 고치기 전 `(old or "") != (new or "")` 비교와 같다."""
    return digest if digest is not None else EMPTY_HASH


def _changed(old: dict, new: dict) -> list[str]:
    out = []
    for name in _FIELD_ORDER:
        if name == "category":
            differs = old["category_id"] != new["category_id"]
        elif name == "body_markdown":
            differs = _norm(old["body_hash"]) != _norm(new["body_hash"])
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
    """(옛 글, 새 글). `old`·`new` 는 `state["body"]`(본문 글)가 붙은 변경이고, 처음 넣은 변경은 `old` 가 None 이다."""
    return _texts(old["state"]["body"] if old else None, old["document_language"] if old else None,
                  new["state"]["body"], new["document_language"], has_old=old is not None)


def count_lines(key: tuple[str, str, bool], old_text: str | None, new_text: str | None) -> tuple[int, int]:
    """`line_key` 하나의 (더해진 줄, 지워진 줄). 처음 넣은 변경은 key[0] 이 "" 이다.

    `_texts` 는 언어 이름의 참거짓만 보므로(두 쪽 모두 코드 파일일 때만 울타리를 벗긴다) key[2] 하나로 충분하다.
    """
    lang = "code" if key[2] else None
    if key[0] == "":
        text = _texts(None, None, new_text, lang, has_old=False)[1]
        return (len(split_lines(text)), 0) if text else (0, 0)
    before, after = _texts(old_text, lang, new_text, lang, has_old=True)
    return count_changes(before or "", after or "")


def apply_line_counts(commits: list[dict], counts: dict) -> None:
    """`plan_commits` 가 비워 둔 줄 수를 채운다. 표에 없는 키는 그대로(None) 둔다."""
    for c in commits:
        key = c["line_key"]
        if key is not None and key in counts:
            c["added_lines"], c["removed_lines"] = counts[key]


def _marked(real_at: str, mark: dict | None) -> dict:
    mark = mark or {}
    when = mark.get("authored_at")
    return {"at": _iso(when) if when else real_at, "recorded_at": real_at if when else None,
            "note": mark.get("note")}


def plan_commits(doc: dict, versions: list[dict], audit: list[dict], marks: dict | None = None) -> list[dict]:
    """오래된 것부터. 본문 글 없이 지문만으로 만든다.

    항목마다 API 의 Commit 필드, `state`(본문 지문 `body_hash`), 줄 수를 셀 키 `line_key` 를 담는다. 셀 것이 없으면
    (`line_key` 가 None) 줄 수는 0, 있으면 None 이고 `apply_line_counts` 로 채운다.
    """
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
            digest = state["body_hash"]
            key = ("", digest, bool(languages[0])) if digest not in (None, EMPTY_HASH) else None
            view = {**_marked(_iso(doc["created_at"]), marks.get(0)), "actor": actor, "action": "created", "fields": [],
                    "version_no": None}
        else:
            row = versions[k - 1]
            prev = states[k - 1]
            fields = _changed(prev, state)
            key = ((_norm(prev["body_hash"]), _norm(state["body_hash"]), bool(languages[k - 1]) and bool(languages[k]))
                   if "body_markdown" in fields else None)
            view = {**_marked(_iso(row["created_at"]), marks.get(row["version_no"])),
                    "actor": {"kind": row["changed_by_kind"], "login_id": row.get("changed_by_login")},
                    "action": _classify(row, entries, used), "fields": fields, "version_no": row["version_no"]}
        original = state["original"]
        commits.append({
            "id": full_ids[k][:length], "document_id": doc["id"], "document_title": doc.get("title"), "seq": k + 1,
            "is_head": k == len(states) - 1, **view,
            "added_lines": None if key else 0, "removed_lines": None if key else 0,
            "restore_version_no": versions[k]["version_no"] if k < len(versions) else None,
            "document_language": languages[k],
            "has_original": doc.get("kind") in ("file", "paper") and original is not None,
            "state": state, "line_key": key,
        })
    return commits


def build_commits(doc: dict, versions: list[dict], audit: list[dict], marks: dict | None = None) -> list[dict]:
    """본문 글을 가진 입력(스냅샷의 `body_markdown`, 자료의 `markdown`)에서 줄 수까지 채운 변경 목록.

    `state["body"]` 에 그 시점의 본문 글을 붙인다(작은 시험과 본문을 이미 가진 쪽이 쓴다). 많은 자료의 목록은
    `plan_commits` 와 저장해 둔 줄 수를 쓴다.
    """
    texts: dict[str, str] = {EMPTY_HASH: ""}
    for v in versions:
        body = v["snapshot"].get("body_markdown")
        if isinstance(body, str):
            texts[_body_hash(body)] = body
    if doc.get("markdown") is not None:
        texts[_body_hash(doc["markdown"])] = doc["markdown"]
    commits = plan_commits(doc, versions, audit, marks)
    apply_line_counts(commits, {c["line_key"]: count_lines(c["line_key"], texts.get(c["line_key"][0]),
                                                           texts.get(c["line_key"][1]))
                                for c in commits if c["line_key"] is not None})
    for c in commits:
        digest = c["state"]["body_hash"]
        c["state"]["body"] = texts.get(digest) if digest is not None else None
    return commits
