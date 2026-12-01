"""Yggdrasil Diff 읽기: 나무, 변경 목록, 차이, 저장 공간 (FR100~FR102, FR106)."""
import base64
from collections.abc import Callable
from datetime import datetime, timezone

from app.application.documents.views import iso
from app.application.errors import AppError
from app.application.objects.store import ObjectStoreService
from app.domain.code_files import language_for
from app.domain.commits import build_commits, diff_texts
from app.domain.text_diff import body_diff

DEFAULT_PER_DOCUMENT, MAX_PER_DOCUMENT = 30, 100
DEFAULT_DOCUMENTS, MAX_DOCUMENTS = 200, 1000
DEFAULT_LOG, MAX_LOG = 50, 200
ACTORS = ("user", "ai", "system")


def commits_of(uow, docs: list[dict]) -> dict[int, list[dict]]:
    """자료 번호 -> 오래된 것부터의 커밋들(`state` 포함)."""
    if not docs:
        return {}
    ids = [d["id"] for d in docs]
    versions, audit = uow.yggdrasil.versions_for(ids), uow.yggdrasil.audit_for(ids)
    marks = uow.change_marks.for_documents(ids)  # 가져온 이력(FR114)의 원래 시각과 메모
    return {d["id"]: build_commits(d, versions[d["id"]], audit, marks.get(d["id"])) for d in docs}


def public(commit: dict) -> dict:
    return {k: v for k, v in commit.items() if k != "state"}


def find_commit(commits: list[dict], commit_id: str) -> dict:
    for c in commits:
        if c["id"] == commit_id:
            return c
    raise AppError("commit.not_found")


def _encode(commit: dict) -> str:
    """cursor 는 마지막 줄의 (보여 주는 시각, 자료 번호, seq) 이다. 쪽 사이에 원래 시각으로 끼어드는 변경이 있어도 안 흔들린다."""
    return base64.urlsafe_b64encode(f"k:{commit['at']}|{commit['document_id']}|{commit['seq']}".encode()).decode()


def _decode(cursor: str | None) -> tuple[str, int, int] | None:
    if not cursor:
        return None
    try:
        at, doc_id, seq = base64.urlsafe_b64decode(cursor.encode()).decode().removeprefix("k:").split("|")
        key = (at, int(doc_id), int(seq))
    except Exception:
        raise AppError("cursor.invalid") from None
    if not (len(at) == 20 and at.endswith("Z") and key[1] >= 0 and key[2] >= 1):
        raise AppError("cursor.invalid")
    return key


def _clamp(value: int | None, default: int, maximum: int) -> int:
    return min(max(value or default, 1), maximum)


class YggdrasilQueries:
    def __init__(self, uow_factory: Callable, clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc)) -> None:
        self._uow = uow_factory
        self._clock = clock

    def tree(self, limit_per_document: int | None = None, max_documents: int | None = None) -> dict:
        per_doc = _clamp(limit_per_document, DEFAULT_PER_DOCUMENT, MAX_PER_DOCUMENT)
        with self._uow() as uow:
            docs, total = uow.yggdrasil.live_documents(limit=_clamp(max_documents, DEFAULT_DOCUMENTS, MAX_DOCUMENTS))
            histories = commits_of(uow, docs)
            storage = self._storage(uow)
        branches: dict[int | None, dict] = {}
        for doc in sorted(docs, key=lambda d: d["id"]):
            cat = doc.get("category")
            path = [p["name"] for p in (cat or {}).get("path", [])]
            top = cat["path"][0]["id"] if cat else None
            branch = branches.setdefault(top, {
                "category": {"id": top, "name": path[0] if path else "", "color_index": (cat or {}).get("color_index", 0)},
                "documents": []})
            commits = histories[doc["id"]]
            branch["documents"].append({
                "document": {"id": doc["id"], "title": doc.get("title") or doc.get("original_name"),
                             "kind": doc["kind"],
                             "language": language_for(doc.get("original_name")) if doc["kind"] in ("file", "paper") else None,
                             "category_path": path},
                "total_commits": len(commits), "commits": [public(c) for c in commits[-per_doc:]]})
        ordered = sorted(branches.values(), key=lambda b: (b["category"]["id"] is None, b["category"]["id"] or 0))
        return {"generated_at": iso(self._clock()), "total_documents": total, "shown_documents": len(docs),
                "branches": ordered, "storage": storage}

    def log(self, document_id: int | None = None, category_id: int | None = None, actor: str | None = None,
            limit: int | None = None, cursor: str | None = None) -> dict:
        if actor is not None and actor not in ACTORS:
            raise AppError("request.invalid", {"field": "actor"})
        n, after = _clamp(limit, DEFAULT_LOG, MAX_LOG), _decode(cursor)
        with self._uow() as uow:
            cats = uow.category_tree.descendants(category_id) if category_id is not None else None
            docs, _ = uow.yggdrasil.live_documents(document_id=document_id, category_ids=cats)
            histories = commits_of(uow, docs)
        rows = [c for h in histories.values() for c in h if actor is None or c["actor"]["kind"] == actor]
        # 보여 주는 시각(at) 기준 최근 것부터. 같은 시각이면 자료 번호, seq 가 큰 것부터라서 순서가 하나로 정해진다.
        rows.sort(key=lambda c: (c["at"], c["document_id"], c["seq"]), reverse=True)
        if after is not None:
            rows = [c for c in rows if (c["at"], c["document_id"], c["seq"]) < after]
        page = rows[:n]
        return {"items": [public(c) for c in page], "next_cursor": _encode(page[-1]) if len(rows) > n else None}

    def diff(self, document_id: int, to: str, from_: str | None = None) -> dict:
        with self._uow() as uow:
            docs, _ = uow.yggdrasil.live_documents(document_id=document_id)
            if not docs:
                raise AppError("document.not_found")
            commits = commits_of(uow, docs)[document_id]
            target = find_commit(commits, to)
            before = find_commit(commits, from_) if from_ else (commits[target["seq"] - 2] if target["seq"] > 1 else None)
            names = {}
            uncategorized = uow.versions_read.uncategorized_id()
            for c in (before, target):
                cid = c["state"]["category_id"] if c else None
                if cid is not None and cid not in names:
                    info = uow.versions_read.category_info(cid)
                    names[cid] = [] if (info is None or cid == uncategorized) else [p["name"] for p in info["path"]]
        old, new = (before["state"] if before else None), target["state"]
        fields = []
        for name, key in (("title", "title"), ("summary", "summary"), ("keywords", "keywords"),
                          ("category", "category_id")):
            b, a = (old[key] if old else None), new[key]
            if old is not None and b != a:
                if name == "category":
                    b, a = names.get(b, []), names.get(a, [])
                fields.append({"field": name, "before": b, "after": a})
        if old is not None and (old["original"] or {}).get("content_hash") != (new["original"] or {}).get("content_hash"):
            fields.append({"field": "original", "before": _brief(old["original"]), "after": _brief(new["original"])})
        old_text, new_text = diff_texts(before, target)  # 코드 파일은 울타리 줄을 뺀 코드끼리
        body = body_diff(old_text, new_text, first=before is None)
        return {"document_id": document_id, "from": public(before) if before else None, "to": public(target),
                "fields": fields, "body": body}

    def storage(self) -> dict:
        with self._uow() as uow:
            return self._storage(uow)

    @staticmethod
    def _storage(uow) -> dict:
        stats = ObjectStoreService(uow.objects).stats()
        return {**stats, "originals": uow.revisions.original_totals()}


def _brief(original: dict | None) -> dict | None:
    if original is None:
        return None
    return {"name": original.get("original_name"), "size_bytes": original.get("size_bytes"),
            "hash": (original.get("content_hash") or "")[:12]}
