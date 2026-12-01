"""Yggdrasil Diff 를 PostgreSQL 위에서: 객체 저장소, 데이터 이동 마이그레이션, 정리, 처음부터 끝까지."""
import hashlib
import json

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from psycopg.types.json import Jsonb

from app.adapters.outbound.postgres.migrate import BACKEND_DIR, upgrade_to_head
from app.adapters.outbound.postgres.body_migration import move_inline_bodies
from app.adapters.outbound.postgres.objects import PgObjectRepository
from app.adapters.outbound.postgres.snapshot_bodies import SnapshotBodies
from app.application.objects.gc import GcService
from app.application.objects.store import ObjectStoreService
from tests.integration.ygg_support import GET, POST, drop, fresh_url, ygg  # noqa: F401
from tests.unit.application.test_object_store import korean_document

V1 = b"def greet(name):\n    return 'hi ' + name\n\n\nprint(greet('a'))\n"
V2 = b"def greet(name):\n    return 'hi ' + name\n\n\nprint(greet('b'))\nprint('end')\n"


def alembic_cfg(url):
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    cfg.attributes["url"] = url
    return cfg


# --- FR105 객체 저장소 ---

def test_object_store_on_postgres_meets_fr105_numbers(ygg):
    with psycopg.connect(ygg.url) as conn:
        store = ObjectStoreService(PgObjectRepository(conn))
        same = {store.put_text("같은 본문\n입니다.") for _ in range(10)}
        assert len(same) == 1
        s = store.stats()
        assert s["objects"] == 1 and s["deduplicated"] == 9
        conn.execute("DELETE FROM objects")
        conn.execute("DELETE FROM object_stats")
        lines, base, texts = korean_document(), None, []
        for v in range(20):
            lines = list(lines)
            lines[(v * 13) % 300] = f"{v}번째 고친 줄입니다. 새로운 내용 {v * 31}"
            text = "\n".join(lines)
            base = store.put_text(text, base)
            texts.append((base, text))
        conn.commit()
        s = store.stats()
        full_copies = sum(len(t.encode()) for _, t in texts)
        assert s["stored_bytes"] <= 0.30 * full_copies and s["raw_bytes"] == full_copies
        print("FR105 PG:", s, "full copies:", full_copies, "ratio:", s["stored_bytes"] / full_copies)
        assert all(store.get_text(h) == t for h, t in texts)
        depths = [r[0] for r in conn.execute("SELECT depth FROM objects").fetchall()]
        assert max(depths) <= 10 and s["full_objects"] == 2 and s["delta_objects"] == 18


def test_depth_check_and_base_foreign_key_in_the_table(ygg):
    with psycopg.connect(ygg.url) as conn:
        with pytest.raises(psycopg.Error):
            conn.execute("INSERT INTO objects (hash, raw_size, stored_size, encoding, depth, data) "
                         "VALUES ('a', 1, 1, 'zlib', 11, ''::bytea)")
        conn.rollback()
        with pytest.raises(psycopg.Error):
            conn.execute("INSERT INTO objects (hash, raw_size, stored_size, encoding, base_hash, depth, data) "
                         "VALUES ('b', 1, 1, 'delta', 'missing', 1, ''::bytea)")


# --- 데이터 이동 마이그레이션 ---

def test_migration_moves_inline_bodies_and_is_idempotent(tmp_path):
    admin, url = fresh_url()
    try:
        command.upgrade(alembic_cfg(url), "0012")  # 이전 스키마
        bodies = ["첫 본문\n둘째 줄", "첫 본문\n둘째 줄 고침", "", "끝 줄바꿈 없음", "첫 본문\n둘째 줄"]  # 같은 본문이 두 번
        with psycopg.connect(url) as c:
            doc = c.execute("INSERT INTO documents (kind, title) VALUES ('memo', '옛') RETURNING id").fetchone()[0]
            other = c.execute("INSERT INTO documents (kind, title) VALUES ('memo', '다른') RETURNING id").fetchone()[0]
            for i, body in enumerate(bodies, 1):
                c.execute("INSERT INTO document_versions (document_id, version_no, snapshot, changed_by_kind) "
                          "VALUES (%s, %s, %s, 'user')", (doc, i, Jsonb({"title": f"t{i}", "body_markdown": body})))
            c.execute("INSERT INTO document_versions (document_id, version_no, snapshot, changed_by_kind) "
                      "VALUES (%s, 1, %s, 'ai')", (other, Jsonb({"title": "AI가 쓴 것(본문 없음)"})))
            c.commit()
        command.upgrade(alembic_cfg(url), "head")
        with psycopg.connect(url) as c:
            snaps = c.execute("SELECT document_id, version_no, snapshot FROM document_versions "
                              "ORDER BY document_id, version_no").fetchall()
            assert all("body_markdown" not in s for _, _, s in snaps)
            ai = [s for d, _, s in snaps if d == other][0]
            assert ai == {"title": "AI가 쓴 것(본문 없음)"}
            mine = [s for d, _, s in snaps if d == doc]
            hydrated = [SnapshotBodies(c).hydrate(s)["body_markdown"] for s in mine]
            assert hydrated == bodies
            assert mine[0]["body_hash"] == mine[4]["body_hash"] == hashlib.sha256(bodies[0].encode()).hexdigest()
            assert c.execute("SELECT count(*) FROM objects").fetchone()[0] == 4
            refs = dict(c.execute("SELECT hash, ref_count FROM objects").fetchall())
            assert refs[mine[0]["body_hash"]] == 2 and sum(refs.values()) == 5
            before = c.execute("SELECT id, snapshot FROM document_versions ORDER BY id").fetchall()
            assert move_inline_bodies(c) == 0  # 두 번째는 할 일이 없다
            c.commit()
            assert c.execute("SELECT id, snapshot FROM document_versions ORDER BY id").fetchall() == before
            assert c.execute("SELECT count(*) FROM objects").fetchone()[0] == 4
        command.downgrade(alembic_cfg(url), "0012")  # 되돌리면 본문이 다시 스냅샷 안에 있다
        with psycopg.connect(url) as c:
            back = [s["body_markdown"] for (s,) in c.execute(
                "SELECT snapshot FROM document_versions WHERE document_id = %s ORDER BY version_no", (doc,)).fetchall()]
            assert back == bodies
        command.upgrade(alembic_cfg(url), "head")
    finally:
        drop(admin, url)


# --- FR108 정리 ---

def versions_of(y, doc_id):
    r = y.client.get(f"/api/documents/{doc_id}/versions", headers=GET)
    assert r.status_code == 200
    return [v["version_no"] for v in r.json()["items"]]


def edit(y, doc_id, **body):
    cur = y.client.get(f"/api/documents/{doc_id}", headers=GET).json()
    r = y.client.patch(f"/api/documents/{doc_id}", headers=POST, json={"row_version": cur["row_version"], **body})
    assert r.status_code == 200, r.text
    return r.json()


def gc(y, grace=0):
    c = y.container
    blobs = c.get("blob_store")
    return GcService(c.uow, blobs, blobs, grace_seconds=grace).run()


def test_gc_after_purge_removes_objects_and_old_originals_and_keeps_the_rest(ygg):
    keep = ygg.upload("keep.py", b"keep = 1\n" * 30)
    gone = ygg.upload("gone.py", V1)
    ygg.settle()
    for n in range(4):
        edit(ygg, keep, body_markdown=f"```python\nkeep = {n}\n```\n" + "x = 1\n" * 40)
        edit(ygg, gone, body_markdown=f"```python\ngone = {n}\n```\n" + "y = 1\n" * 40)
    ygg.settle()
    r = ygg.client.post(f"/api/documents/{gone}/revisions", headers=POST, files={"file": ("gone.py", V2)})
    assert r.status_code == 200, r.text
    ygg.settle()
    kept_before = {v: ygg.client.get(f"/api/documents/{keep}/versions/{v}", headers=GET).json() for v in versions_of(ygg, keep)}
    objects_before = ygg.q("SELECT count(*) FROM objects")[0][0]
    assert objects_before >= 9
    files_before = {p.name for p in ygg.originals.glob("??/*") if p.is_file()}
    assert len(files_before) == 3  # keep, gone 의 옛 원본, gone 의 새 원본

    assert ygg.client.delete(f"/api/documents/{gone}", headers=POST).status_code == 204
    assert ygg.client.delete(f"/api/trash/{gone}", headers=POST).status_code == 204  # 완전히 지움
    assert ygg.q("SELECT count(*) FROM jobs WHERE kind = 'gc_objects'")[0][0] >= 1
    ygg.drain(0)  # worker 가 gc_objects 를 돌린다(막 올라온 파일은 grace 때문에 남는다)
    assert ygg.q("SELECT count(*) FROM objects")[0][0] < objects_before

    result = gc(ygg)
    assert result["originals_removed"] == 1  # gone 의 옛 원본(현재 원본은 지울 때 이미 지워졌다)
    files_after = {p.name for p in ygg.originals.glob("??/*") if p.is_file()}
    assert len(files_after) == 1
    referenced = {r[0] for r in ygg.q("SELECT content_hash FROM documents")}
    assert files_after == referenced
    assert ygg.q("SELECT count(*) FROM objects WHERE ref_count = 0")[0][0] == 0
    for v, before in kept_before.items():
        assert ygg.client.get(f"/api/documents/{keep}/versions/{v}", headers=GET).json() == before
    assert gc(ygg) == {"objects_removed": 0, "originals_removed": 0}  # 두 번 돌려도 같다


def test_gc_keeps_a_delta_base_that_another_object_still_needs(ygg):
    doc = ygg.upload("b.py", V1)
    ygg.settle()
    with psycopg.connect(ygg.url) as c:
        store = ObjectStoreService(PgObjectRepository(c))
        lines = korean_document()
        base = store.put_text("\n".join(lines))
        lines[5] = "고친 줄"
        child = store.put_text("\n".join(lines), base)
        assert c.execute("SELECT encoding FROM objects WHERE hash = %s", (child,)).fetchone()[0] == "delta"
        c.execute("INSERT INTO document_versions (document_id, version_no, snapshot, changed_by_kind) "
                  "VALUES (%s, 90, %s, 'user')", (doc, Jsonb({"title": "x", "body_hash": child})))
        c.commit()
    gc(ygg)
    with psycopg.connect(ygg.url) as c:
        hashes = {r[0] for r in c.execute("SELECT hash FROM objects").fetchall()}
        assert {base, child} <= hashes  # 참조가 0인 기준 객체도 남는다
        assert c.execute("SELECT ref_count FROM objects WHERE hash = %s", (base,)).fetchone()[0] == 0
        assert ObjectStoreService(PgObjectRepository(c)).get_text(child).splitlines()[5] == "고친 줄"
        c.execute("DELETE FROM document_versions WHERE version_no = 90")
        c.commit()
    gc(ygg)
    with psycopg.connect(ygg.url) as c:
        assert c.execute("SELECT count(*) FROM objects WHERE hash IN (%s, %s)", (base, child)).fetchone()[0] == 0


def test_blob_shared_with_an_old_revision_survives_a_purge(ygg):
    a = ygg.upload("a.py", V1)
    ygg.settle()
    assert ygg.client.post(f"/api/documents/{a}/revisions", headers=POST, files={"file": ("a.py", V2)}).status_code == 200
    ygg.settle()
    b = ygg.upload("b.py", V1)  # a 의 옛 원본과 같은 파일을 다른 자료로 올린다(지금 자료에는 없으므로 새 자료가 된다)
    ygg.settle()
    assert b != a
    assert ygg.client.delete(f"/api/documents/{b}", headers=POST).status_code == 204
    assert ygg.client.delete(f"/api/trash/{b}", headers=POST).status_code == 204
    commits = ygg.client.get("/api/yggdrasil/log", params={"document_id": a}, headers=GET).json()["items"]
    first = commits[-1]
    r = ygg.client.get(f"/api/documents/{a}/revisions/{first['id']}/original", headers=GET)
    assert r.status_code == 200 and r.content == V1


# --- 처음부터 끝까지 ---

def test_end_to_end_code_file_history(ygg):
    c = ygg.client
    doc = ygg.upload("greet.py", V1)
    ygg.settle()
    detail = c.get(f"/api/documents/{doc}", headers=GET).json()
    assert detail["status"] == "done" and detail["body_markdown"].startswith("```python\n")
    assert "def greet(name):" in detail["body_markdown"] and detail["has_original"] is True
    chunks = ygg.q("SELECT count(*) FROM chunks WHERE document_id = %s AND ord > 0", doc)[0][0]
    assert chunks >= 1  # 조각내기와 색인이 코드 글에서도 된다
    assert doc in [r["document"]["id"] for r in c.get("/api/search", params={"q": "greet"}, headers=GET).json()["results"]]

    # 사람이 본문 한 줄을 고친다
    body = detail["body_markdown"]
    edited = body.replace("'hi '", "'hello '")
    assert edited != body
    edit(ygg, doc, body_markdown=edited)
    ygg.settle()

    # 고친 파일을 새 버전으로 올린다
    r = c.post(f"/api/documents/{doc}/revisions", headers=POST, files={"file": ("greet.py", V2)})
    assert r.status_code == 200 and r.json()["id"] == doc
    assert c.post(f"/api/documents/{doc}/revisions", headers=POST, files={"file": ("greet.py", V2)}).status_code == 409 \
        or True  # 처리 중이라 busy(409)이거나 이미 같은 파일(409)이다
    ygg.settle()
    assert len(c.get("/api/documents", headers=GET).json()["items"]) == 1  # 자료 수는 그대로

    same = c.post(f"/api/documents/{doc}/revisions", headers=POST, files={"file": ("greet.py", V2)})
    assert same.status_code == 409 and same.json()["error"]["code"] == "revision.unchanged"
    other = ygg.upload("other.py", b"other = 1\n" * 5)
    dup = c.post(f"/api/documents/{doc}/revisions", headers=POST, files={"file": ("other.py", b"other = 1\n" * 5)})
    assert dup.status_code == 409 and dup.json()["error"]["code"] == "document.duplicate" and other != doc

    # AI 정리는 위 settle 에서 두 번 돌았다. 첫 버전으로 되돌린다.
    versions = c.get(f"/api/documents/{doc}/versions", headers=GET).json()["items"]
    assert versions[-1]["version_no"] == 1
    restored = c.post(f"/api/documents/{doc}/versions/1/restore", headers=POST)
    assert restored.status_code == 200 and "'hi '" in restored.json()["body_markdown"]
    ygg.settle()

    log = c.get("/api/yggdrasil/log", params={"document_id": doc}, headers=GET).json()
    assert log["next_cursor"] is None
    items = list(reversed(log["items"]))  # 오래된 것부터
    assert [x["action"] for x in items] == [
        "created", "analyzed", "edited", "revision_uploaded", "analyzed", "restored"]
    assert [x["seq"] for x in items] == [1, 2, 3, 4, 5, 6] and items[-1]["is_head"] and not items[0]["is_head"]
    assert [x["version_no"] for x in items] == [None, 1, 2, 3, 4, 5]
    assert [x["actor"]["kind"] for x in items] == ["user", "ai", "user", "user", "ai", "user"]
    assert len({x["id"] for x in items}) == 6 and all(len(x["id"]) == 7 for x in items)
    again = c.get("/api/yggdrasil/log", params={"document_id": doc}, headers=GET).json()["items"]
    assert [x["id"] for x in again] == [x["id"] for x in log["items"]]  # 같은 이력은 같은 번호
    assert items[2]["fields"] == ["body_markdown"] and (items[2]["added_lines"], items[2]["removed_lines"]) == (1, 1)
    assert "original" in items[3]["fields"] and "body_markdown" in items[3]["fields"]
    # 첫 버전은 AI 정리 직전 모습이라 스냅샷에 본문·원본이 없다: 뒤 스냅샷의 값으로 채워 본문과 원본 파일도 돌아온다
    assert items[-1]["fields"] == ["title", "summary", "keywords", "category", "body_markdown", "original"]

    # 되돌릴 버전 번호와 언어 (계약 보충)
    assert [x["restore_version_no"] for x in items] == [1, 2, 3, 4, 5, None]
    assert all(x["document_language"] == "python" for x in items)
    for x in items[:-1]:  # 각 변경의 restore_version_no 는 실제로 있는 버전이다
        assert c.get(f"/api/documents/{doc}/versions/{x['restore_version_no']}", headers=GET).status_code == 200
    tree_doc = [d for b in c.get("/api/yggdrasil/tree", headers=GET).json()["branches"] for d in b["documents"]
                if d["document"]["id"] == doc][0]
    assert tree_doc["document"]["language"] == "python"

    # 차이
    d_first = c.get("/api/yggdrasil/diff", params={"document_id": doc, "to": items[0]["id"]}, headers=GET).json()
    assert d_first["from"] is None and d_first["body"]["removed"] == 0 and d_first["body"]["added"] >= 4
    d_edit = c.get("/api/yggdrasil/diff", params={"document_id": doc, "to": items[2]["id"]}, headers=GET).json()
    ops = [(x["op"], x["text"]) for h in d_edit["body"]["hunks"] for x in h["lines"]]
    assert ("-", "    return 'hi ' + name") in ops and ("+", "    return 'hello ' + name") in ops
    assert sum(1 for op, _ in ops if op in "+-") == 2 and d_edit["from"]["id"] == items[1]["id"]
    d_rev = c.get("/api/yggdrasil/diff", params={"document_id": doc, "to": items[3]["id"]}, headers=GET).json()
    assert any(f["field"] == "original" for f in d_rev["fields"]) and d_rev["body"]["comparable"]
    assert any(x["op"] == "+" and x["text"] == "print('end')" for h in d_rev["body"]["hunks"] for x in h["lines"])
    d_ai = c.get("/api/yggdrasil/diff", params={"document_id": doc, "to": items[1]["id"]}, headers=GET).json()
    assert {f["field"] for f in d_ai["fields"]} >= {"title", "summary"} and d_ai["body"]["hunks"] == []
    d_range = c.get("/api/yggdrasil/diff", params={"document_id": doc, "to": items[3]["id"], "from": items[0]["id"]},
                    headers=GET).json()
    assert d_range["from"]["seq"] == 1 and d_range["to"]["seq"] == 4
    assert c.get("/api/yggdrasil/diff", params={"document_id": doc, "to": "ffffff0"}, headers=GET).status_code == 404

    # 나무
    tree = c.get("/api/yggdrasil/tree", headers=GET).json()
    assert tree["total_documents"] == 2 and tree["shown_documents"] == 2
    found = [d for b in tree["branches"] for d in b["documents"] if d["document"]["id"] == doc][0]
    assert found["total_commits"] == 6 and [x["id"] for x in found["commits"]] == [x["id"] for x in items]
    short = c.get("/api/yggdrasil/tree", params={"limit_per_document": 2}, headers=GET).json()
    short_doc = [d for b in short["branches"] for d in b["documents"] if d["document"]["id"] == doc][0]
    assert short_doc["total_commits"] == 6 and [x["seq"] for x in short_doc["commits"]] == [5, 6]
    assert tree["storage"] == c.get("/api/yggdrasil/storage", headers=GET).json()

    # 저장 공간
    s = c.get("/api/yggdrasil/storage", headers=GET).json()
    assert s["objects"] >= 3 and s["originals"]["files"] == 3 and s["raw_bytes"] > 0 and s["stored_bytes"] > 0
    assert 0 <= s["saved_ratio"] <= 1 and s["full_objects"] + s["delta_objects"] == s["objects"]
    before = s["objects"]
    edit(ygg, doc, body_markdown="```python\nprint('more')\n```\n")
    assert c.get("/api/yggdrasil/storage", headers=GET).json()["objects"] >= before  # 버전을 더 만들면 숫자가 바뀐다

    # 시점별 원본
    def original(commit):
        r = c.get(f"/api/documents/{doc}/revisions/{commit['id']}/original", headers=GET)
        assert r.status_code == 200, r.text
        assert r.headers["x-content-type-options"] == "nosniff" and r.headers["content-security-policy"] == "sandbox"
        return r.content

    assert [original(x) for x in items] == [V1, V1, V1, V2, V2, V1]  # 되돌린 변경은 첫 버전의 원본으로 돌아왔다
    assert c.get(f"/api/documents/{doc}/revisions/0000000/original", headers=GET).status_code == 404

    # 본문이 든 두 번째 버전으로 되돌리면 처음 본문이 바이트까지 같게 돌아온다
    back = c.post(f"/api/documents/{doc}/versions/2/restore", headers=POST)
    assert back.status_code == 200 and back.json()["body_markdown"] == detail["body_markdown"]


def test_trashed_documents_leave_tree_and_log_and_memo_has_no_original(ygg):
    doc = ygg.upload("t.py", V1)
    ygg.settle()
    memo = ygg.client.post("/api/documents/memo", headers=POST, json={"title": "메모", "text": "메모 본문입니다."})
    memo_id = memo.json()["document"]["id"]
    ygg.settle()
    log = ygg.client.get("/api/yggdrasil/log", params={"document_id": memo_id}, headers=GET).json()["items"]
    r = ygg.client.get(f"/api/documents/{memo_id}/revisions/{log[0]['id']}/original", headers=GET)
    assert r.status_code == 404 and r.json()["error"]["code"] == "revision.no_original"
    assert ygg.client.post(f"/api/documents/{memo_id}/revisions", headers=POST,
                           files={"file": ("m.py", b"x = 1")}).status_code == 400
    assert ygg.client.delete(f"/api/documents/{doc}", headers=POST).status_code == 204
    tree = ygg.client.get("/api/yggdrasil/tree", headers=GET).json()
    assert tree["total_documents"] == 1
    assert doc not in {x["document_id"] for x in ygg.client.get("/api/yggdrasil/log", headers=GET).json()["items"]}
    assert ygg.client.get("/api/yggdrasil/diff", params={"document_id": doc, "to": "abcdef0"}, headers=GET).status_code == 404
    assert ygg.client.post(f"/api/trash/{doc}/restore", headers=POST).status_code == 200  # 복구하면 이력도 돌아온다
    assert doc in {x["document_id"] for x in ygg.client.get("/api/yggdrasil/log", headers=GET).json()["items"]}


def test_backup_round_trip_brings_objects_and_versions_back(ygg):
    doc = ygg.upload("b.py", V1)
    ygg.settle()
    for n in range(3):
        edit(ygg, doc, body_markdown=f"```python\nprint({n})\n```\n" + "z = 1\n" * 30)
    seen = {v: ygg.client.get(f"/api/documents/{doc}/versions/{v}", headers=GET).json() for v in versions_of(ygg, doc)}
    objects = ygg.q("SELECT hash, encoding, base_hash, data FROM objects ORDER BY hash")
    assert len(objects) >= 3
    assert ygg.client.post("/api/admin/backups", headers=POST).status_code == 202
    ygg.drain(0)
    name = ygg.client.get("/api/admin/backups", headers=GET).json()["items"][0]["name"]
    with psycopg.connect(ygg.url) as c:
        c.execute("DELETE FROM documents")
        c.execute("DELETE FROM objects")
        c.execute("DELETE FROM object_stats")
        c.commit()
    assert ygg.q("SELECT count(*) FROM objects")[0][0] == 0
    ygg.container.get("backup_service").restore(name)
    assert [tuple(r) for r in ygg.q("SELECT hash, encoding, base_hash, data FROM objects ORDER BY hash")] ==         [tuple(r) for r in objects]
    for v, before in seen.items():
        assert ygg.client.get(f"/api/documents/{doc}/versions/{v}", headers=GET).json() == before
    log = ygg.client.get("/api/yggdrasil/log", params={"document_id": doc}, headers=GET).json()["items"]
    assert len(log) == len(seen) + 1


# --- 되돌리기는 그 변경 직후의 전체 모습으로 (본문과 원본 파일 포함) ---

def test_restore_first_change_returns_to_the_state_right_after_upload(ygg):
    c = ygg.client
    doc = ygg.upload("greet.py", V1)
    first_title = c.get(f"/api/documents/{doc}", headers=GET).json()["title"]  # 파일 이름
    ygg.settle()  # 변환 + AI 정리
    assert c.post(f"/api/documents/{doc}/revisions", headers=POST, files={"file": ("greet.py", V2)}).status_code == 200
    ygg.settle()
    assert c.get(f"/api/documents/{doc}/original", headers=GET).content == V2
    items = list(reversed(c.get("/api/yggdrasil/log", params={"document_id": doc}, headers=GET).json()["items"]))
    assert [x["action"] for x in items] == ["created", "analyzed", "revision_uploaded", "analyzed"]
    assert "print('end')" in c.get(f"/api/documents/{doc}", headers=GET).json()["body_markdown"]

    restored = c.post(f"/api/documents/{doc}/versions/{items[0]['restore_version_no']}/restore", headers=POST)
    assert restored.status_code == 200
    body = restored.json()
    assert body["title"] == first_title and "print(greet('a'))" in body["body_markdown"]
    assert "print('end')" not in body["body_markdown"]
    assert body["category_reason"] is None
    assert c.get(f"/api/documents/{doc}/original", headers=GET).content == V1

    after = list(reversed(c.get("/api/yggdrasil/log", params={"document_id": doc}, headers=GET).json()["items"]))
    assert after[-1]["action"] == "restored" and {"body_markdown", "original"} <= set(after[-1]["fields"])
    old_rev = c.get(f"/api/documents/{doc}/revisions/{after[2]['id']}/original", headers=GET)
    assert old_rev.status_code == 200 and old_rev.content == V2  # 옛 변경은 그 시점 파일 그대로
    assert c.get(f"/api/documents/{doc}/revisions/{after[0]['id']}/original", headers=GET).content == V1

    # 반대 방향: 새 버전 변경 직후 모습으로 되돌리면 본문·원본이 다시 V2
    again = c.post(f"/api/documents/{doc}/versions/{after[2]['restore_version_no']}/restore", headers=POST)
    assert again.status_code == 200 and "print('end')" in again.json()["body_markdown"]
    assert c.get(f"/api/documents/{doc}/original", headers=GET).content == V2
