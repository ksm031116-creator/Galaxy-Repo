"""application 테스트용 메모리 가짜들. 저장소 메서드 모양은 PostgreSQL 어댑터와 같다."""
import copy
import hashlib
from datetime import datetime, timedelta, timezone

from app.application.audit.writer import Actor
from app.application.ports.analysis_store import CategoryInfo
from app.application.ports.ingest import (
    Article, ConversionError, ConversionResult, FetchedPage, FetchError, ReceivedFile, TooLarge,
)

ACTOR = Actor(kind="user", account_id=1, login_id="owner")


def now():
    return datetime.now(timezone.utc)


class Store:
    def __init__(self):
        self.docs: dict[int, dict] = {}
        self.texts: dict[int, dict] = {}
        self.versions: list[dict] = []
        self.marks: dict[tuple[int, int], dict] = {}
        self.chunks: dict[int, list] = {}
        self.chunk_model: dict[int, str] = {}
        self.doc_embeddings: dict[int, list] = {}
        self.jobs: list[dict] = []
        self.audit: list[dict] = []
        self.categories = {1: {"id": 1, "parent_id": None, "name": "미분류", "description": "uncategorized", "depth": 1,
                               "color_index": None, "is_new": False, "center_x": None, "center_y": None,
                               "center_z": None, "deleted_at": None},
                           2: {"id": 2, "parent_id": None, "name": "브랜드", "description": "d", "depth": 1,
                               "color_index": 2, "is_new": False, "center_x": 1.0, "center_y": 0.0,
                               "center_z": 2.0, "deleted_at": None}}
        self.stars: dict[int, dict] = {}
        self.settings: dict = {}
        self.next_id = 1

    def new_id(self):
        self.next_id += 1
        return self.next_id


class FakeUow:
    """들어올 때 복사해 두었다가, 오류가 나면 되돌린다(전부 되거나 전부 안 되거나)."""

    def __init__(self, store: Store):
        self.store = store
        self.documents = _Docs(store)
        self.document_texts = _Texts(store)
        self.document_versions = _Versions(store)
        self.chunks = _Chunks(store)
        self.jobs = _Jobs(store)
        self.audit = _Audit(store)
        self.change_marks = _ChangeMarks(store)
        self.categories_read = _Cats(store)
        self.settings_read = _Settings(store)
        self.analysis_store = _CatStore(store)

    def __enter__(self):
        self._snap = copy.deepcopy(self.store.__dict__)
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type is not None:
            self.store.__dict__.clear()
            self.store.__dict__.update(self._snap)

    def commit(self):
        pass

    def rollback(self):
        self.store.__dict__.clear()
        self.store.__dict__.update(self._snap)


class _Docs:
    def __init__(self, s):
        self.s = s

    def add(self, *, kind, original_name, source_url, content_hash, mime, size_bytes, title, uploaded_by):
        if content_hash and any(d["content_hash"] == content_hash for d in self.s.docs.values()):
            return None
        i = self.s.new_id()
        t = now()
        self.s.docs[i] = dict(
            id=i, kind=kind, original_name=original_name, source_url=source_url, content_hash=content_hash, mime=mime,
            size_bytes=size_bytes, title=title, summary=None, keywords=[], category_id=1, category_reason=None,
            category_root_id=None, category_by=None, title_locked=False, summary_locked=False, category_locked=False, status="queued",
            status_detail=None, partial_summary=False, uploaded_by=uploaded_by, row_version=1, deleted_at=None,
            purge_after=None, created_at=t, updated_at=t)
        return i

    def _view(self, d):
        d = copy.deepcopy(d)
        c = self.s.categories.get(d["category_id"])
        d["category"] = ({"id": c["id"], "name": c["name"], "color_index": c["color_index"] or 0,
                          "path": [{"id": c["id"], "name": c["name"]}]} if c else None)
        d["uploader"] = {"id": d["uploaded_by"], "login_id": "owner"}
        r = self.s.categories.get(d.get("category_root_id"))
        d["category_root"] = None
        if r and not r["deleted_at"] and not r.get("merged_into_id"):
            chain, cur = [], r
            while cur is not None:
                chain.append({"id": cur["id"], "name": cur["name"]})
                cur = self.s.categories.get(cur["parent_id"]) if cur["parent_id"] else None
            d["category_root"] = {"id": r["id"], "name": r["name"], "path": chain[::-1]}
        t = self.s.texts.get(d["id"], {})
        d["markdown"], d["converter"], d["quality_note"] = t.get("markdown"), t.get("converter"), t.get("quality_note")
        return d

    def find_by_hash(self, h):
        for d in self.s.docs.values():
            if d["content_hash"] == h:
                return self._view(d)
        return None

    def get(self, doc_id, include_deleted=False, for_update=False):
        d = self.s.docs.get(doc_id)
        if d is None or (d["deleted_at"] and not include_deleted):
            return None
        return self._view(d)

    def _filtered(self, category_id, status, kind):
        rows = [d for d in self.s.docs.values() if not d["deleted_at"]]
        if category_id is not None:
            rows = [d for d in rows if d["category_id"] == category_id]
        if status:
            rows = [d for d in rows if d["status"] == status]
        if kind:
            rows = [d for d in rows if d["kind"] == kind]
        return sorted(rows, key=lambda d: -d["id"])

    def list(self, *, category_id=None, status=None, kind=None, limit=50, after_id=None):
        rows = self._filtered(category_id, status, kind)
        if after_id is not None:
            rows = [d for d in rows if d["id"] < after_id]
        return [self._view(d) for d in rows[:limit]]

    def count(self, *, category_id=None, status=None, kind=None):
        return len(self._filtered(category_id, status, kind))

    def update(self, doc_id, fields, *, bump_version=False):
        d = self.s.docs[doc_id]
        d.update(fields)
        d["updated_at"] = now()
        if bump_version:
            d["row_version"] += 1

    def soft_delete(self, doc_id, deleted_by, days):
        d = self.s.docs[doc_id]
        d["deleted_at"] = now()
        d["purge_after"] = now() + timedelta(days=days)

    def due_for_purge(self):
        return [copy.deepcopy(d) for d in self.s.docs.values()
                if d["deleted_at"] and d["purge_after"] and d["purge_after"] <= now()]

    def delete_permanently(self, doc_id):
        self.s.docs.pop(doc_id)
        self.s.texts.pop(doc_id, None)
        self.s.chunks.pop(doc_id, None)

    def counts(self):
        live = [d for d in self.s.docs.values() if not d["deleted_at"]]
        proc = {"queued", "converting", "indexing", "analyzing", "waiting_ai"}
        return {"total": len(live), "processing": sum(d["status"] in proc for d in live),
                "failed": sum(d["status"] in ("convert_failed", "ai_failed") for d in live)}


class _Texts:
    def __init__(self, s):
        self.s = s

    def get(self, doc_id):
        return copy.deepcopy(self.s.texts.get(doc_id))

    def upsert(self, doc_id, markdown, converter, quality_note):
        self.s.texts[doc_id] = dict(markdown=markdown, converter=converter, quality_note=quality_note)


class _Versions:
    def __init__(self, s):
        self.s = s

    def add_snapshot(self, doc_id, snapshot, changed_by_kind, changed_by):
        n = 1 + sum(v["document_id"] == doc_id for v in self.s.versions)
        self.s.versions.append(dict(document_id=doc_id, version_no=n, snapshot=snapshot, kind=changed_by_kind))
        return n


class _ChangeMarks:
    def __init__(self, s):
        self.s = s

    def add(self, doc_id, version_no, authored_at, note):
        self.s.marks[(doc_id, version_no)] = {"authored_at": authored_at, "note": note}

    def for_documents(self, ids):
        out = {i: {} for i in ids}
        for (doc_id, version_no), mark in self.s.marks.items():
            if doc_id in out:
                out[doc_id][version_no] = dict(mark)
        return out


class _Chunks:
    def __init__(self, s):
        self.s = s

    def replace_all(self, doc_id, records, model, doc_embedding):
        self.s.chunks[doc_id] = list(records)
        self.s.chunk_model[doc_id] = model
        if doc_embedding is not None:
            self.s.doc_embeddings[doc_id] = doc_embedding

    def replace_meta(self, doc_id, record, model):
        rest = [r for r in self.s.chunks.get(doc_id, []) if r.ord != 0]
        self.s.chunks[doc_id] = [record] + rest
        self.s.chunk_model[doc_id] = model


class _Jobs:
    def __init__(self, s):
        self.s = s

    def enqueue(self, kind, lane, payload, document_id=None, requested_by=None, priority=0, run_after=None):
        i = self.s.new_id()
        self.s.jobs.append(dict(id=i, kind=kind, lane=lane, payload=payload, document_id=document_id,
                                requested_by=requested_by, priority=priority, status="queued"))
        return i

    def queue_counts(self):
        out = {"ingest": 0, "ai": 0}
        for j in self.s.jobs:
            if j["status"] in ("queued", "running", "waiting_quota"):
                out[j["lane"]] += 1
        return out


class _Audit:
    def __init__(self, s):
        self.s = s

    def append(self, **kw):
        self.s.audit.append(kw)


class _Cats:
    def __init__(self, s):
        self.s = s

    def exists(self, cid):
        c = self.s.categories.get(cid)
        return bool(c and not c["deleted_at"])

    def list_with_counts(self):
        out = []
        for c in self.s.categories.values():
            n = sum(1 for d in self.s.docs.values() if d["category_id"] == c["id"] and not d["deleted_at"])
            out.append({**c, "document_count": n, "is_uncategorized": c["description"] == "uncategorized"})
        return out

    def star_rows(self):
        rows = []
        for d in self.s.docs.values():
            if d["deleted_at"]:
                continue
            p = self.s.stars.get(d["id"])
            rows.append(dict(document_id=d["id"], title=d["title"], category_id=d["category_id"], status=d["status"],
                             created_at=d["created_at"], x=p and p[0], y=p and p[1], z=p and p[2],
                             layout_version=p and p[3]))
        return rows


class _CatStore:
    """analysis_store 중 카테고리 만들기에 쓰는 부분만 Store.categories 위에 얹은 가짜."""

    def __init__(self, s):
        self.s = s

    def lock_categories(self):
        pass

    def active_categories(self, with_stats=False):
        return [CategoryInfo(c["id"], c["name"], c["description"], c.get("slot_index"),
                             (c["center_x"], c["center_y"], c["center_z"]) if c["center_x"] is not None else None,
                             c["color_index"], c["description"] == "uncategorized", parent_id=c["parent_id"],
                             depth=c["depth"])
                for c in self.s.categories.values() if not c["deleted_at"] and not c.get("merged_into_id")]

    def next_slot_index(self):
        return max([c.get("slot_index") or 0 for c in self.s.categories.values()] + [0]) + 1

    def create_category(self, name, description, slot_index, center, color_index, parent_id=None, depth=1):
        i = self.s.new_id()
        self.s.categories[i] = {"id": i, "parent_id": parent_id, "name": name, "description": description,
                                "depth": depth, "color_index": color_index, "is_new": True, "slot_index": slot_index,
                                "center_x": center[0], "center_y": center[1], "center_z": center[2],
                                "deleted_at": None}
        return i

    def get_setting(self, key, default=None):
        return self.s.settings.get(key, default)


class _Settings:
    def __init__(self, s):
        self.s = s

    def get(self, key):
        return self.s.settings.get(key)


class FakeBlobs:
    def __init__(self, limit_ok=True):
        self.files: dict[str, bytes] = {}
        self.temps: dict[str, bytes] = {}

    def receive(self, stream, limit):
        data = stream.read(limit + 1)
        if len(data) > limit:
            raise TooLarge()
        sha = hashlib.sha256(data).hexdigest()
        token = f"tmp-{len(self.temps)}-{sha[:6]}"
        self.temps[token] = data
        return ReceivedFile(token, sha, len(data), data[:16])

    def commit(self, received):
        self.files[received.sha256] = self.temps.pop(received.token)

    def discard(self, received):
        self.temps.pop(received.token, None)

    def path(self, sha):
        return f"/blob/{sha}"

    def head(self, sha, n=16):
        return self.files[sha][:n]

    def exists(self, sha):
        return sha in self.files

    def delete(self, sha):
        self.files.pop(sha, None)


class FakeConverter:
    def __init__(self, text="# 제목\n\n본문입니다. " * 30, error: str | None = None, quality=None):
        self.text, self.error, self.quality = text, error, quality
        self.calls = []

    def convert(self, path, file_name):
        self.calls.append((path, file_name))
        if self.error:
            raise ConversionError(self.error)
        return ConversionResult(self.text, "fake", self.quality)


class FakeFetcher:
    def __init__(self, html="<html>x</html>", error: str | None = None):
        self.html, self.error, self.urls = html, error, []

    def fetch(self, url):
        self.urls.append(url)
        if self.error:
            raise FetchError(self.error)
        return FetchedPage(url, self.html)


class FakeExtractor:
    def __init__(self, title="기사 제목", markdown="기사 본문입니다. " * 30):
        self.title, self.markdown = title, markdown

    def extract(self, html, url):
        return Article(self.title, self.markdown)
