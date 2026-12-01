"""Yggdrasil Diff 읽기: 첫 화면 카테고리 수, 나무, 변경 목록, 차이, 저장 공간 (FR100~FR102, FR106).

목록과 나무는 본문 글을 꺼내지 않는다(본문 지문으로 번호를 만들고, 줄 수는 저장해 둔 것을 읽는다). 본문 글은 차이
보기 한 건의 두 본문과, 아직 세지 않은 줄 수를 셀 때만 꺼낸다(`line_stats`).
"""
import base64
from collections.abc import Callable
from datetime import datetime, timezone

from app.application.documents.views import iso
from app.application.errors import AppError
from app.application.objects.store import ObjectStoreService
from app.application.yggdrasil.history import commits_of, find_commit, public
from app.application.yggdrasil.line_stats import ensure_line_counts
from app.domain.code_files import language_for
from app.domain.commits import EMPTY_HASH, diff_texts
from app.domain.text_diff import body_diff

__all__ = ["YggdrasilQueries", "commits_of", "find_commit", "public"]

DEFAULT_PER_DOCUMENT, MAX_PER_DOCUMENT = 30, 100
DEFAULT_DOCUMENTS, MAX_DOCUMENTS = 200, 1000
DEFAULT_PER_CATEGORY, MAX_PER_CATEGORY = 12, 80
DEFAULT_LOG, MAX_LOG = 50, 200
ACTORS = ("user", "ai", "system")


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


def _branch_of(cat: dict | None, anchor: int | None) -> tuple[int | None, str]:
    """큰 가지. 필터가 없으면 맨 위 카테고리, 있으면 그 카테고리의 바로 아래 카테고리(바로 든 자료는 그 카테고리)."""
    if not cat:
        return None, ""
    path = cat["path"]
    at = next((i for i, p in enumerate(path) if p["id"] == anchor), None) if anchor is not None else None
    node = path[0] if at is None else path[min(at + 1, len(path) - 1)]
    return node["id"], node["name"]


class YggdrasilQueries:
    def __init__(self, uow_factory: Callable, clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc)) -> None:
        self._uow = uow_factory
        self._clock = clock

    def tree(self, limit_per_document: int | None = None, max_documents: int | None = None,
             category_id: int | None = None, direct_category_ids: list[int] | None = None,
             max_per_category: int | None = None) -> dict:
        """자료가 max_documents 보다 많으면 변경이 많은 자료부터, 같으면 최근에 바뀐 것부터 고른다(FR106).

        direct_category_ids 가 있으면 그 카테고리들에 **바로 든** 자료만, 카테고리마다 따로 max_per_category 개까지
        같은 기준으로 고르고, 가지는 그 카테고리 자신이다(category_id·max_documents 는 쓰지 않는다).
        """
        per_doc = _clamp(limit_per_document, DEFAULT_PER_DOCUMENT, MAX_PER_DOCUMENT)
        direct = direct_category_ids is not None
        with self._uow() as uow:
            if direct:
                docs, total = uow.yggdrasil.live_documents_direct(
                    sorted(set(direct_category_ids)), _clamp(max_per_category, DEFAULT_PER_CATEGORY, MAX_PER_CATEGORY))
            else:
                cats = None
                if category_id is not None:
                    cats = uow.category_tree.descendants(category_id)
                    if not cats:
                        raise AppError("category.not_found")
                docs, total = uow.yggdrasil.live_documents(
                    category_ids=cats, limit=_clamp(max_documents, DEFAULT_DOCUMENTS, MAX_DOCUMENTS), order="commits")
            histories = commits_of(uow, docs)
            shown = {d["id"]: histories[d["id"]][-per_doc:] for d in docs}
            ensure_line_counts(uow, [c for commits in shown.values() for c in commits])
            storage = self._storage(uow)
        branches: dict[int | None, dict] = {}
        for doc in sorted(docs, key=lambda d: d["id"]):
            cat = doc.get("category")
            path = [p["name"] for p in (cat or {}).get("path", [])]
            branch_id, branch_name = (cat["id"], cat["name"]) if direct else _branch_of(cat, category_id)
            branch = branches.setdefault(branch_id, {
                "category": {"id": branch_id, "name": branch_name, "color_index": (cat or {}).get("color_index", 0)},
                "documents": []})
            branch["documents"].append({
                "document": {"id": doc["id"], "title": doc.get("title") or doc.get("original_name"),
                             "kind": doc["kind"],
                             "language": language_for(doc.get("original_name")) if doc["kind"] in ("file", "paper") else None,
                             "category_path": path},
                "total_commits": len(histories[doc["id"]]), "commits": [public(c) for c in shown[doc["id"]]]})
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
            ensure_line_counts(uow, page)  # 줄 수는 이 쪽의 변경만
        return {"items": [public(c) for c in page], "next_cursor": _encode(page[-1]) if len(rows) > n else None}

    def diff(self, document_id: int, to: str, from_: str | None = None) -> dict:
        with self._uow() as uow:
            docs, _ = uow.yggdrasil.live_documents(document_id=document_id)
            if not docs:
                raise AppError("document.not_found")
            commits = commits_of(uow, docs)[document_id]
            target = find_commit(commits, to)
            before = find_commit(commits, from_) if from_ else (commits[target["seq"] - 2] if target["seq"] > 1 else None)
            pair = [c for c in (before, target) if c is not None]
            ensure_line_counts(uow, pair)
            hashes = sorted({c["state"]["body_hash"] for c in pair} - {None, EMPTY_HASH})
            texts = {**(uow.yggdrasil.texts_for(hashes) if hashes else {}), EMPTY_HASH: ""}
            for c in pair:
                digest = c["state"]["body_hash"]
                c["state"]["body"] = texts[digest] if digest is not None else None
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

    def overview(self) -> dict:
        """첫 화면: 지워지지 않은 모든 카테고리(id 순)와, 그 카테고리·아래 카테고리에 든 자료 수와 변경 수의 합.

        변경 수는 나무·목록과 같다: `plan_commits` 는 처음 넣음 하나에 저장된 버전마다 하나씩 변경을 만든다
        (`_states` = 버전 + 1). 그래서 자료별 변경 수 = 버전 수 + 1 이고, 나무가 자료를 고를 때 쓰는 버전 수 세기와
        같은 수다. 이력을 만들지 않고 카테고리별 (자료 수, 버전 수)만 한 번에 센다(본문·줄 수를 읽지 않는다).
        자료는 자기 카테고리에서 살아 있는 위 카테고리를 따라 올라가며 더한다(지운 카테고리에서 끊긴다:
        `category_tree.descendants` 가 지운 카테고리 아래로 내려가지 않는 것과 같다).
        """
        with self._uow() as uow:
            cats = uow.yggdrasil.live_categories()
            direct = uow.yggdrasil.live_counts_by_category()
        parent = {c["id"]: c["parent_id"] for c in cats}
        counts = {c["id"]: [0, 0] for c in cats}
        for row in direct:
            cid, seen = row["category_id"], set()
            while cid in parent and cid not in seen:
                seen.add(cid)
                counts[cid][0] += row["documents"]
                counts[cid][1] += row["documents"] + row["versions"]  # 자료마다 버전 수 + 1
                cid = parent[cid]
        return {"generated_at": iso(self._clock()),
                "categories": [{"id": c["id"], "parent_id": c["parent_id"], "name": c["name"],
                                "color_index": c["color_index"], "documents": counts[c["id"]][0],
                                "commits": counts[c["id"]][1]} for c in sorted(cats, key=lambda c: c["id"])]}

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
