"""FR100~FR103: 새 버전 올리기, 변경 목록, 차이, 시점별 원본 (메모리 가짜 저장소)."""
import io
from datetime import timedelta

import pytest

from app.application.documents.revisions import RevisionService
from app.application.documents.service import DocumentService
from app.application.documents.versions import VersionService
from app.application.errors import AppError
from app.application.ingest.intake import IntakeService
from app.application.yggdrasil.queries import YggdrasilQueries
from app.domain.commits import build_commits
from app.domain.line_delta import content_hash
from app.domain.versions import snapshot_of
from tests.unit.fakes_lane import _VersionsRead as _BaseVersionsRead
from app.application.objects.store import ObjectStoreService
from tests.unit.application.test_object_store import FakeObjects
from tests.unit.fakes import ACTOR, FakeBlobs, FakeUow, Store, _Docs, now


class _Revisions:
    def __init__(self, s):
        self.s = s

    def set_original(self, doc_id, content_hash, original_name, mime, size_bytes, *, reconvert=True):
        self.s.docs[doc_id].update(content_hash=content_hash, original_name=original_name, mime=mime,
                                   size_bytes=size_bytes)
        if reconvert:
            self.s.docs[doc_id].update(status="queued", status_detail=None)
            self.s.docs[doc_id]["row_version"] += 1

    def original_totals(self):
        return {"files": len({d["content_hash"] for d in self.s.docs.values() if d["content_hash"]}), "bytes": 0}


class _Ygg:
    def __init__(self, s):
        self.s = s

    def live_documents(self, *, document_id=None, category_ids=None, limit=None, order="recent"):
        docs = [d for d in self.s.docs.values() if not d["deleted_at"]
                and (document_id is None or d["id"] == document_id)
                and (category_ids is None or d["category_id"] in category_ids)]
        docs.sort(key=lambda d: (d["updated_at"], d["id"]), reverse=True)
        if order == "commits":
            docs.sort(key=lambda d: sum(v["document_id"] == d["id"] for v in self.s.versions), reverse=True)
        total = len(docs)
        return [_Docs(self.s)._view(d) for d in docs[:limit]], total

    def texts_for(self, hashes):
        """본문 지문 -> 글. 버전 스냅샷과 지금 본문에서 찾는다."""
        texts = [v["snapshot"]["body_markdown"] for v in self.s.versions
                 if isinstance(v["snapshot"].get("body_markdown"), str)]
        texts += [t["markdown"] for t in self.s.texts.values()]
        found = {content_hash(t): t for t in texts}
        return {h: found[h] for h in hashes if h in found}

    def versions_for(self, ids):
        out = {i: [] for i in ids}
        for v in self.s.versions:
            if v["document_id"] in out:
                out[v["document_id"]].append({
                    "version_no": v["version_no"], "snapshot": v["snapshot"], "changed_by_kind": v["kind"],
                    "changed_by_login": "owner", "change_set_id": None, "created_at": v["at"]})
        return out

    def audit_for(self, ids):
        return [{"at": a["at"], "action": a["action"], "target_id": a["target_id"], "actor_kind": a["actor_kind"],
                 "actor_login_id": a["actor_login_id"], "detail": a["detail"]} for a in self.s.audit if "at" in a]


class _DiffStats:
    def __init__(self):
        self.rows = {}

    def get_many(self, keys):
        return {k: self.rows[k] for k in keys if k in self.rows}

    def put_many(self, counts):
        for k, v in counts.items():
            self.rows.setdefault(k, v)


class _Tree:
    def descendants(self, cid):
        return [cid]


class _VersionsRead(_BaseVersionsRead):
    def category_info(self, cid):
        return {"id": cid, "name": "브랜드", "path": [{"id": cid, "name": "브랜드"}]}


class _StampedVersions:
    """시각을 붙여 버전을 쌓는다(같은 묶음의 변경 로그와 같은 시각)."""

    def __init__(self, s):
        self.s = s

    def add_snapshot(self, doc_id, snapshot, kind, by):
        n = 1 + sum(v["document_id"] == doc_id for v in self.s.versions)
        self.s.versions.append(dict(document_id=doc_id, version_no=n, snapshot=snapshot, kind=kind, at=self.s.clock))
        return n


class _StampedAudit:
    def __init__(self, s):
        self.s = s

    def append(self, **kw):
        self.s.audit.append({**kw, "at": self.s.clock})


class _DescTree:
    def descendants(self, cid):
        return {7: [7, 2]}.get(cid, [cid])


class Uow(FakeUow):
    def __init__(self, store):
        super().__init__(store)
        self.document_versions = _StampedVersions(store)
        self.audit = _StampedAudit(store)
        self.revisions = _Revisions(store)
        self.yggdrasil = _Ygg(store)
        self.objects = store.objects
        self.category_tree = _Tree()
        self.versions_read = _VersionsRead(store)
        if not hasattr(store, "diff_stats"):
            store.diff_stats = _DiffStats()
        self.diff_stats = store.diff_stats


@pytest.fixture
def env():
    store = Store()
    store.objects = FakeObjects()
    store.diff_stats = _DiffStats()
    base = now()
    store.clock = base
    tick = {"n": 0}

    def advance():
        tick["n"] += 1
        store.clock = base + timedelta(seconds=tick["n"] * 10)

    blobs = FakeBlobs()
    uow = lambda: Uow(store)  # noqa: E731
    intake = IntakeService(uow, blobs)
    docs, revisions, versions = DocumentService(uow, blobs), RevisionService(uow, blobs), VersionService(uow)
    advance()
    r = intake.upload_file(ACTOR, "a.py", "text/x-python", io.BytesIO(b"print(1)\n"))
    doc_id = r["document"]["id"]
    store.docs[doc_id].update(status="done", title="코드", summary="요약", keywords=["x"], category_id=2,
                              created_at=store.clock)
    store.texts[doc_id] = {"markdown": "```python\nprint(1)\n```\n", "converter": "code", "quality_note": None}
    return store, blobs, docs, revisions, versions, YggdrasilQueries(uow), doc_id, advance


def revise(env, data: bytes, name="a.py"):
    store, blobs, docs, revisions, versions, q, i, advance = env
    advance()
    return revisions.upload(ACTOR, i, name, "text/x-python", io.BytesIO(data))


def test_revision_keeps_one_document_and_adds_a_commit(env):
    store, blobs, docs, revisions, versions, q, i, advance = env
    old_hash = store.docs[i]["content_hash"]
    out = revise(env, b"print(2)\n")
    assert len(store.docs) == 1 and out["status"] == "queued" and out["row_version"] == 2
    assert store.docs[i]["content_hash"] != old_hash and old_hash in blobs.files and store.docs[i]["content_hash"] in blobs.files
    snap = store.versions[-1]["snapshot"]
    assert snap["original"]["content_hash"] == old_hash and snap["body_markdown"].startswith("```python")
    assert store.audit[-1]["action"] == "document.revision_uploaded"
    job = store.jobs[-1]
    assert job["kind"] == "convert" and job["payload"] == {"document_id": i} and job["lane"] == "ingest"
    log = q.log(document_id=i)["items"]
    assert [c["action"] for c in log] == ["revision_uploaded", "created"] and log[0]["fields"] == ["original"]


def test_identical_file_is_refused_without_a_new_version(env):
    store, blobs, docs, revisions, versions, q, i, advance = env
    before = len(store.versions)
    with pytest.raises(AppError) as e:
        revise(env, b"print(1)\n")
    assert e.value.code == "revision.unchanged" and len(store.versions) == before and len(store.jobs) == 1


def test_file_held_by_another_document_is_a_duplicate(env):
    store, blobs, docs, revisions, versions, q, i, advance = env
    IntakeService(lambda: Uow(store), blobs).upload_file(ACTOR, "b.py", None, io.BytesIO(b"other\n"))
    with pytest.raises(AppError) as e:
        revise(env, b"other\n")
    assert e.value.code == "document.duplicate" and e.value.detail["document_id"] != i
    assert not any(b"other" in v for v in blobs.temps.values())


def test_empty_file_too_large_busy_and_non_file_documents(env):
    store, blobs, docs, revisions, versions, q, i, advance = env
    with pytest.raises(AppError) as e:
        revise(env, b"")
    assert e.value.code == "upload.empty"
    small = RevisionService(lambda: Uow(store), blobs, max_bytes=4)
    with pytest.raises(AppError) as e:
        small.upload(ACTOR, i, "a.py", None, io.BytesIO(b"too long"))
    assert e.value.code == "upload.too_large"
    store.docs[i]["status"] = "analyzing"
    with pytest.raises(AppError) as e:
        revise(env, b"x = 1\n")
    assert e.value.code == "document.busy"
    store.docs[i]["status"] = "done"
    store.docs[i]["kind"] = "memo"
    with pytest.raises(AppError) as e:
        revise(env, b"x = 1\n")
    assert e.value.code == "document.invalid"
    with pytest.raises(AppError) as e:
        revisions.upload(ACTOR, 999, "a.py", None, io.BytesIO(b"x"))
    assert e.value.code == "document.not_found"


def test_original_at_each_commit(env):
    store, blobs, docs, revisions, versions, q, i, advance = env
    first_hash = store.docs[i]["content_hash"]
    revise(env, b"print(2)\n", "a2.py")
    store.docs[i]["status"] = "done"
    second_hash = store.docs[i]["content_hash"]
    revise(env, b"print(3)\n", "a3.py")
    commits = [c for c in reversed(q.log(document_id=i)["items"])]
    assert [c["action"] for c in commits] == ["created", "revision_uploaded", "revision_uploaded"]
    files = []
    for c in commits:
        path, name = revisions.original(i, c["id"])
        files.append((path, name))
    assert files[0] == (f"/blob/{first_hash}", "a.py")
    assert files[1] == (f"/blob/{second_hash}", "a2.py")
    assert files[2][1] == "a3.py"
    with pytest.raises(AppError) as e:
        revisions.original(i, "0000000")
    assert e.value.code == "commit.not_found"


def test_memo_has_no_original(env):
    store, blobs, docs, revisions, versions, q, i, advance = env
    store.docs[i].update(kind="memo", content_hash=None)
    head = q.log(document_id=i)["items"][0]
    with pytest.raises(AppError) as e:
        revisions.original(i, head["id"])
    assert e.value.code == "revision.no_original"


def test_log_filters_pages_and_rejects_bad_input(env):
    store, blobs, docs, revisions, versions, q, i, advance = env
    for n in range(4):
        advance()
        cur = docs.get(i)
        docs.patch(ACTOR, i, {"row_version": cur["row_version"], "title": f"제목{n}"})
    page = q.log(limit=2)
    assert len(page["items"]) == 2 and page["next_cursor"]
    rest = q.log(limit=2, cursor=page["next_cursor"])
    assert len(rest["items"]) == 2 and rest["next_cursor"] is not None
    last = q.log(limit=2, cursor=rest["next_cursor"])
    assert len(last["items"]) == 1 and last["next_cursor"] is None
    assert q.log(actor="ai")["items"] == [] and len(q.log(actor="user")["items"]) == 5
    assert q.log(category_id=99)["items"] == [] and len(q.log(category_id=2)["items"]) == 5
    with pytest.raises(AppError) as e:
        q.log(cursor="zzz")
    assert e.value.code == "cursor.invalid"
    with pytest.raises(AppError) as e:
        q.log(actor="robot")
    assert e.value.code == "request.invalid"
    seqs = [c["seq"] for c in q.log()["items"]]
    assert seqs == sorted(seqs, reverse=True)


def test_diff_of_an_edit_shows_field_and_line_changes(env):
    store, blobs, docs, revisions, versions, q, i, advance = env
    advance()
    cur = docs.get(i)
    docs.patch(ACTOR, i, {"row_version": cur["row_version"], "title": "새 코드", "body_markdown": "```python\nprint(2)\n```\n"})
    head = q.log(document_id=i)["items"][0]
    d = q.diff(i, head["id"])
    assert d["from"]["seq"] == 1 and d["to"]["id"] == head["id"]
    assert d["fields"] == [{"field": "title", "before": "코드", "after": "새 코드"}]
    ops = [(x["op"], x["text"]) for h in d["body"]["hunks"] for x in h["lines"]]
    assert ("-", "print(1)") in ops and ("+", "print(2)") in ops and d["body"]["added"] == 1


def test_diff_field_value_types_and_total_lines(env):
    store, blobs, docs, revisions, versions, q, i, advance = env
    advance()
    cur = docs.get(i)
    docs.patch(ACTOR, i, {"row_version": cur["row_version"], "summary": "새 요약", "keywords": ["a", "b"],
                          "category_id": 1, "body_markdown": "```python\nprint(1)\n```\nmore\n"})
    advance()
    revise(env, b"print(9)\n", "z.py")
    log = q.log(document_id=i)["items"]
    d = q.diff(i, log[1]["id"])  # 고치기
    by = {f["field"]: f for f in d["fields"]}
    assert by["summary"] == {"field": "summary", "before": "요약", "after": "새 요약"}
    assert by["keywords"]["before"] == ["x"] and by["keywords"]["after"] == ["a", "b"]
    assert by["category"]["before"] == ["브랜드"] and by["category"]["after"] == []  # 미분류는 빈 배열
    assert "body_markdown" not in by and d["body"]["old_total_lines"] == 3 and d["body"]["new_total_lines"] == 4
    r = q.diff(i, log[0]["id"])  # 새 버전 올리기
    o = {f["field"]: f for f in r["fields"]}["original"]
    assert o["before"]["name"] == "a.py" and o["after"]["name"] == "z.py"
    assert len(o["after"]["hash"]) == 12 and set(o["after"]) == {"name", "size_bytes", "hash"}


def test_restore_version_no_and_language_in_log_and_tree(env):
    store, blobs, docs, revisions, versions, q, i, advance = env
    advance()
    cur = docs.get(i)
    docs.patch(ACTOR, i, {"row_version": cur["row_version"], "title": "새"})
    items = list(reversed(q.log(document_id=i)["items"]))
    assert [c["restore_version_no"] for c in items] == [1, None]
    assert all(c["document_language"] == "python" for c in items)
    t = q.tree()
    assert t["branches"][0]["documents"][0]["document"]["language"] == "python"
    assert t["branches"][0]["documents"][0]["commits"][0]["restore_version_no"] == 1


def test_log_category_filter_includes_descendants(env):
    store, blobs, docs, revisions, versions, q, i, advance = env
    q._uow = lambda: _DescUow(store)
    assert len(q.log(category_id=7)["items"]) == 1  # 7 의 아래 카테고리 2 에 든 자료
    assert q.log(category_id=8)["items"] == []


def test_diff_of_first_commit_is_all_added_and_unknown_commit_is_404(env):
    store, blobs, docs, revisions, versions, q, i, advance = env
    first = q.log(document_id=i)["items"][0]
    d = q.diff(i, first["id"])
    assert d["from"] is None and d["fields"] == [] and d["body"]["removed"] == 0
    # 코드 파일은 울타리 줄을 빼고 견준다: 줄 수와 줄 번호가 실제 파일과 같다
    assert d["body"]["added"] == 1 and d["body"]["new_total_lines"] == 1 and first["added_lines"] == 1
    assert d["body"]["hunks"][0]["lines"] == [{"op": "+", "old_no": None, "new_no": 1, "text": "print(1)"}]
    for call in (lambda: q.diff(i, "abcdefg"), lambda: q.diff(i, first["id"], "abcdefg")):
        with pytest.raises(AppError) as e:
            call()
        assert e.value.code == "commit.not_found"
    with pytest.raises(AppError) as e:
        q.diff(999, first["id"])
    assert e.value.code == "document.not_found"


def test_diff_without_text_is_not_comparable(env):
    store, blobs, docs, revisions, versions, q, i, advance = env
    del store.texts[i]
    first = q.log(document_id=i)["items"][0]
    assert q.diff(i, first["id"])["body"]["comparable"] is False


def test_diff_between_two_chosen_commits(env):
    store, blobs, docs, revisions, versions, q, i, advance = env
    for n in range(3):
        advance()
        cur = docs.get(i)
        docs.patch(ACTOR, i, {"row_version": cur["row_version"], "body_markdown": f"본문{n}\n"})
    commits = list(reversed(q.log(document_id=i)["items"]))
    d = q.diff(i, commits[3]["id"], commits[1]["id"])
    assert d["from"]["seq"] == 2 and d["to"]["seq"] == 4


def test_tree_groups_by_top_category_and_limits_commits(env):
    store, blobs, docs, revisions, versions, q, i, advance = env
    for n in range(5):
        advance()
        cur = docs.get(i)
        docs.patch(ACTOR, i, {"row_version": cur["row_version"], "title": f"제목{n}"})
    t = q.tree(limit_per_document=3)
    assert t["total_documents"] == 1 and t["shown_documents"] == 1 and t["generated_at"].endswith("Z")
    branch = t["branches"][0]
    assert branch["category"] == {"id": 2, "name": "브랜드", "color_index": 2}
    doc = branch["documents"][0]
    assert doc["total_commits"] == 6 and [c["seq"] for c in doc["commits"]] == [4, 5, 6]
    assert doc["commits"][-1]["is_head"] and "state" not in doc["commits"][0]
    assert doc["document"] == {"id": i, "title": "제목4", "kind": "file", "language": "python", "category_path": ["브랜드"]}
    assert t["storage"]["originals"]["files"] == 1


def test_trashed_documents_are_not_in_tree_or_log(env):
    store, blobs, docs, revisions, versions, q, i, advance = env
    docs.delete(ACTOR, i)
    assert q.tree()["branches"] == [] and q.log()["items"] == []


def test_storage_numbers_follow_the_object_store(env):
    store, blobs, docs, revisions, versions, q, i, advance = env
    assert q.storage()["objects"] == 0
    ObjectStoreService(store.objects).put_text("가\n나\n")
    s = q.storage()
    assert s["objects"] == 1 and s["full_objects"] == 1 and s["delta_objects"] == 0 and "saved_ratio" in s
    assert set(s) >= {"raw_bytes", "stored_bytes", "deduplicated", "originals"}


def test_ids_match_the_pure_rule(env):
    store, blobs, docs, revisions, versions, q, i, advance = env
    advance()
    cur = docs.get(i)
    docs.patch(ACTOR, i, {"row_version": cur["row_version"], "title": "x"})
    uow = Uow(store)
    doc = uow.documents.get(i)
    expected = [c["id"] for c in build_commits(doc, uow.yggdrasil.versions_for([i])[i], uow.yggdrasil.audit_for([i]))]
    assert [c["id"] for c in reversed(q.log(document_id=i)["items"])] == expected


class _DescUow(Uow):
    def __init__(self, store):
        super().__init__(store)
        self.category_tree = _DescTree()
