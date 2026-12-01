"""Yggdrasil 이 자료·변경이 많아도 빠른가 (PostgreSQL).

평소에는 작은 규모(자료 60개·변경 300개)로 같은 길을 지난다. `GA_SCALE_TEST=1` 이면 자료 1,250개·변경 2,700개
(본문 20KB 안팎, 일부 100KB, 한 자료 변경 40개)로 재고 시간을 출력한다. 단언은 2초로 넉넉히 둔다(목표는 0.5초).
"""
import hashlib
import os
import time

import psycopg
import pytest
from alembic import command

from app.adapters.outbound.postgres.migrate import upgrade_to_head
from app.adapters.outbound.postgres.owner import ensure_owner
from app.adapters.outbound.postgres.snapshot_bodies import SnapshotBodies
from app.application.objects.store import ObjectStoreService
from app.bootstrap.container import build_container
from app.bootstrap.settings import load_settings
from tests.integration.test_yggdrasil_pg import alembic_cfg
from tests.integration.ygg_scale_support import seed
from tests.integration.ygg_support import drop, fresh_url
from tests.unit.domain import commits_reference as reference

SCALE = os.environ.get("GA_SCALE_TEST") == "1"
LIMIT_SECONDS = 2.0


def _container(url, tmp):
    return build_container(load_settings({"DATABASE_URL": url, "ORIGINALS_DIR": str(tmp / "o"),
                                          "MODELS_DIR": str(tmp / "m")}))


@pytest.fixture(scope="module")
def seeded(tmp_path_factory):
    admin, url = fresh_url()
    upgrade_to_head(url)
    docs, commits = (1250, 2700) if SCALE else (60, 300)
    with psycopg.connect(url) as c:
        ensure_owner(c, "owner")
        t = time.perf_counter()
        info = seed(c, docs, commits)
        print(f"\nseeded {docs} documents / {commits} changes in {time.perf_counter() - t:.1f}s")
    container = _container(url, tmp_path_factory.mktemp("scale"))
    t = time.perf_counter()
    filled = container.get("diff_stats_filler").run(budget_seconds=3600)
    print(f"precomputed line counts: {filled} in {time.perf_counter() - t:.1f}s")
    yield url, container, info, (docs, commits)
    drop(admin, url)


def _timed(fn):
    fn()  # 처음 한 번(연결·캐시 준비)
    t = time.perf_counter()
    out = fn()
    return out, time.perf_counter() - t


def _reference_log(url, doc_ids):
    """고치기 전 방식(본문을 모두 꺼내 계산)으로 만든 변경 목록. 번호·줄 수가 같은지 견준다."""
    out = []
    with psycopg.connect(url) as c:
        bodies = SnapshotBodies(c)
        container_docs = c.execute(
            "SELECT d.id, d.kind, d.original_name, d.content_hash, d.mime, d.size_bytes, d.title, d.summary, d.keywords, "
            "d.category_id, d.created_at, t.markdown FROM documents d LEFT JOIN document_texts t ON t.document_id = d.id "
            "WHERE d.id = ANY(%s)", (doc_ids,)).fetchall()
        audit = [dict(zip(("at", "action", "target_id", "actor_kind", "actor_login_id", "detail"), r)) for r in c.execute(
            "SELECT at, action, target_id, actor_kind, actor_login_id, detail FROM audit_log ORDER BY id").fetchall()]
        marks = {}
        for doc_id, no, when, note in c.execute("SELECT document_id, version_no, authored_at, note FROM change_marks"):
            marks.setdefault(doc_id, {})[no] = {"authored_at": when, "note": note}
        for row in container_docs:
            d = dict(zip(("id", "kind", "original_name", "content_hash", "mime", "size_bytes", "title", "summary",
                          "keywords", "category_id", "created_at", "markdown"), row))
            d["uploader"] = {"login_id": None}
            versions = [dict(zip(("version_no", "snapshot", "changed_by_kind", "change_set_id", "created_at"), r))
                        for r in c.execute("SELECT version_no, snapshot, changed_by_kind, change_set_id, created_at "
                                           "FROM document_versions WHERE document_id = %s ORDER BY version_no", (d["id"],))]
            for v in versions:
                v["snapshot"] = bodies.hydrate(v["snapshot"])
                v["changed_by_login"] = None
            out += reference.build_commits(d, versions, audit, marks.get(d["id"]))
    return {(c["document_id"], c["seq"]): c for c in out}


def test_ids_and_line_counts_match_the_old_full_body_computation(seeded):
    url, container, info, _ = seeded
    q = container.get("yggdrasil_queries")
    doc_ids = info["docs"][:3] + info["docs"][-3:]
    ref = _reference_log(url, doc_ids)
    for doc_id in doc_ids:
        for c in q.log(document_id=doc_id, limit=200)["items"]:
            r = ref[(c["document_id"], c["seq"])]
            assert (c["id"], c["at"], c["fields"], c["action"], c["added_lines"], c["removed_lines"], c["note"]) == \
                   (r["id"], r["at"], r["fields"], r["action"], r["added_lines"], r["removed_lines"], r["note"])


def test_requests_stay_fast_after_precomputing(seeded):
    url, container, info, (docs, commits) = seeded
    q = container.get("yggdrasil_queries")
    mid = info["categories"][1]  # 학습 › 생성형 AI와 서비스개발 (아래 카테고리 셋 포함)
    timings = {}
    log, timings["log?limit=50"] = _timed(lambda: q.log(limit=50))
    tree, timings["tree"] = _timed(lambda: q.tree())
    sub, timings["tree?category_id"] = _timed(lambda: q.tree(category_id=mid))
    clog, timings["log?category_id"] = _timed(lambda: q.log(category_id=mid, limit=50))
    twelve = info["categories"][:12]  # 가지 확대 화면: 카테고리 12개 × 12개
    direct, timings["tree?direct_category_ids(12x12)"] = _timed(
        lambda: q.tree(direct_category_ids=twelve, max_per_category=12))
    first = log["items"][-1]
    _, timings["diff"] = _timed(lambda: q.diff(first["document_id"], first["id"]))
    overview, timings["overview"] = _timed(lambda: q.overview())
    print(f"\nYGGDRASIL TIMINGS ({docs} documents / {commits} changes): "
          + ", ".join(f"{k} {v:.3f}s" for k, v in timings.items()))
    assert len(log["items"]) == 50 and log["next_cursor"]
    assert tree["total_documents"] == docs and tree["shown_documents"] == min(docs, 200)
    shown = [d["total_commits"] for b in tree["branches"] for d in b["documents"]]
    assert max(shown) == 40  # 변경이 많은 자료부터 고른다
    assert sub["total_documents"] < docs and all(d["document"]["category_path"][:2] == ["학습", "생성형 AI와 서비스개발"]
                                                  for b in sub["branches"] for d in b["documents"])
    assert all(c["added_lines"] is not None for c in clog["items"])
    assert {b["category"]["id"] for b in direct["branches"]} <= set(twelve)
    assert all(len(b["documents"]) <= 12 for b in direct["branches"])
    assert all(d["document"]["category_path"][-1] == b["category"]["name"]
               for b in direct["branches"] for d in b["documents"])
    assert direct["shown_documents"] == sum(len(b["documents"]) for b in direct["branches"]) > 0
    by_id = {c["id"]: c for c in overview["categories"]}
    assert sum(by_id[c]["documents"] for c in info["categories"] if by_id[c]["parent_id"] is None) == docs
    assert sum(by_id[c]["commits"] for c in info["categories"] if by_id[c]["parent_id"] is None) == commits
    assert by_id[mid]["commits"] == sum(d["total_commits"] for b in sub["branches"] for d in b["documents"])
    assert by_id[mid]["documents"] == sub["total_documents"]
    for name, seconds in timings.items():
        assert seconds < LIMIT_SECONDS, (name, seconds)
    if SCALE:
        assert timings["overview"] < 0.3, timings["overview"]  # 첫 화면 목표


def test_requests_do_not_read_bodies_once_filled(seeded, monkeypatch):
    _, container, info, _ = seeded
    q = container.get("yggdrasil_queries")

    def no_body_reads(self, digest):
        raise AssertionError(f"body read: {digest}")

    monkeypatch.setattr(ObjectStoreService, "get_text", no_body_reads)
    q.log(limit=50)
    q.log(category_id=info["categories"][0], limit=50)
    q.tree()
    q.tree(category_id=info["categories"][0])
    q.tree(direct_category_ids=info["categories"][:12])


def test_document_text_hash_matches_python_for_any_text(seeded):
    url, _, info, _ = seeded
    texts = ["한글 본문\r\n둘째 줄 😀\n", "", "끝 줄바꿈 없음", "\t탭과 \\ 역슬래시 'quote' \"dq\""]
    with psycopg.connect(url) as c:
        doc = info["docs"][0]
        for text in texts:
            c.execute("UPDATE document_texts SET markdown = %s WHERE document_id = %s", (text, doc))
            got = c.execute("SELECT body_hash FROM document_texts WHERE document_id = %s", (doc,)).fetchone()[0]
            assert got == hashlib.sha256(text.encode("utf-8")).hexdigest()
        c.rollback()


def test_gc_drops_line_counts_of_hashes_nobody_uses(seeded):
    url, container, _, _ = seeded
    with psycopg.connect(url) as c:
        c.execute("INSERT INTO diff_stats (old_hash, new_hash, code, added, removed) VALUES "
                  "('', 'gone-hash', false, 1, 0), ('gone-old', 'gone-new', true, 1, 1)")
        before = c.execute("SELECT count(*) FROM diff_stats").fetchone()[0]
        c.commit()
    container.get("gc_service").run()
    with psycopg.connect(url) as c:
        after = c.execute("SELECT count(*) FROM diff_stats").fetchone()[0]
        left = c.execute("SELECT count(*) FROM diff_stats WHERE new_hash LIKE 'gone%%'").fetchone()[0]
    assert left == 0 and after == before - 2


def test_migration_fills_body_hash_for_existing_texts(tmp_path):
    admin, url = fresh_url()
    try:
        command.upgrade(alembic_cfg(url), "0014")
        with psycopg.connect(url) as c:
            doc = c.execute("INSERT INTO documents (kind, title) VALUES ('memo', '옛') RETURNING id").fetchone()[0]
            c.execute("INSERT INTO document_texts (document_id, markdown) VALUES (%s, %s)", (doc, "옛 본문\r\n"))
        upgrade_to_head(url)
        with psycopg.connect(url) as c:
            got = c.execute("SELECT body_hash FROM document_texts WHERE document_id = %s", (doc,)).fetchone()[0]
        assert got == hashlib.sha256("옛 본문\r\n".encode("utf-8")).hexdigest()
    finally:
        drop(admin, url)
