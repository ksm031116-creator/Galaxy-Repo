"""PgAnalysisStore·PgAiJobStore와 AI 일의 순서를 진짜 PostgreSQL로 (설계 §6.6, §10.3, §12.2)."""
import threading
from datetime import UTC, datetime, timedelta

import psycopg
import pytest

from app.adapters.outbound.postgres.ai_jobs import PgAiJobStore
from app.adapters.outbound.postgres.analysis_store import PgAnalysisStore
from app.adapters.outbound.postgres.repositories import REPOSITORY_FACTORIES
from app.adapters.outbound.postgres.unit_of_work import PostgresUnitOfWork
from app.application.analyze.analyze_document import AnalyzeDocument
from app.application.analyze.category_review import ReviewCategories
from app.application.analyze.scheduled import CheckCategoryReview, ReportAiState
from app.application.ports.ai_runner import AiCallResult, AiUsage
from app.application.ports.analysis_store import AuditEntry
from app.application.search.answers import AnswerQuestion, GetJob, RequestAnswer
from app.application.search.search_documents import SearchDocuments
from app.domain import galaxy_layout
from tests.integration.fresh_db import own_db_url  # noqa: F401  (모듈 전용 시험용 데이터베이스)
from tests.eval.seed import insert_category, insert_document, owner_id, uncategorized_id

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)


@pytest.fixture
def store(conn):
    return PgAnalysisStore(conn)


@pytest.fixture
def jobs(conn):
    return PgAiJobStore(conn)


def test_load_document_with_text_locks_and_embedding(conn, store):
    d, _ = insert_document(conn, "제목", "본문입니다", ai_title=False, status="analyzing")
    conn.execute("UPDATE documents SET title_locked = true, doc_embedding = '[0.5,0.25]' WHERE id = %s", (d,))
    got = store.load_document(d, for_update=True)
    assert got.markdown == "본문입니다" and got.title_locked and not got.summary_locked
    assert got.embedding == (0.5, 0.25) and got.title is None and got.deleted is False
    assert store.load_document(-1) is None


def test_document_without_text_has_no_markdown(conn, store):
    d, _ = insert_document(conn, "빈", "", ai_title=False)
    assert store.load_document(d).markdown is None


def test_write_analysis_bumps_row_version_and_rejects_unknown_fields(conn, store):
    d, _ = insert_document(conn, "제목", "본문", ai_title=False, status="analyzing")
    before = store.load_document(d).row_version
    new = store.write_analysis(d, {"title": "새 제목", "keywords": ["a", "b"], "category_by": "ai"}, "done", None)
    got = store.load_document(d)
    assert new == before + 1 == got.row_version and got.title == "새 제목" and got.keywords == ("a", "b")
    assert got.status == "done"
    with pytest.raises(ValueError):
        store.write_analysis(d, {"row_version": 1}, "done", None)


def test_versions_are_numbered_per_document(conn, store):
    d, _ = insert_document(conn, "제목", "본문")
    store.add_version(d, {"title": "a"}, "ai", None, None)
    store.add_version(d, {"title": "b"}, "ai", None, None)
    rows = conn.execute("SELECT version_no, snapshot->>'title' FROM document_versions WHERE document_id = %s"
                        " ORDER BY version_no", (d,)).fetchall()
    assert rows == [(1, "a"), (2, "b")]


def test_categories_slots_stats_and_merge(conn, store):
    a = insert_category(conn, "브랜드", slot_index=1, color_index=0, center=(1.0, 0.0, 2.0))
    store.lock_categories()
    slot = store.next_slot_index()
    b = store.create_category("브랜딩", "같은 뜻", slot, (3.0, 0.0, 4.0), 5)
    d1, _ = insert_document(conn, "옮길 자료", "x", category_id=b)
    d2, _ = insert_document(conn, "잠긴 자료", "y", category_id=b)
    conn.execute("UPDATE documents SET category_locked = true WHERE id = %s", (d2,))
    cats = {c.id: c for c in store.active_categories(with_stats=True)}
    assert cats[b].document_count == 2 and set(cats[b].sample_titles) == {"옮길 자료", "잠긴 자료"}
    assert cats[a].center == (1.0, 0.0, 2.0) and cats[uncategorized_id(conn)].is_uncategorized
    row = conn.execute("SELECT is_new, depth, created_by_kind, slot_index FROM categories WHERE id = %s",
                       (b,)).fetchone()
    assert row == (True, 1, "ai", slot)
    moved = store.move_category_documents(b, a)
    assert moved == [(d1, "옮길 자료")] and store.count_locked_documents(b) == 1
    store.mark_merged(b, a)
    assert b not in {c.id for c in store.active_categories()}


def test_star_is_inserted_only_once(conn, store):
    d, _ = insert_document(conn, "별", "x")
    assert store.insert_star(d, (1.0, 2.0, 3.0)) is True
    assert store.insert_star(d, (9.0, 9.0, 9.0)) is False
    assert store.star_exists(d)
    assert conn.execute("SELECT x, y, z FROM star_positions WHERE document_id = %s", (d,)).fetchone() == (1.0, 2.0, 3.0)


def test_records_and_settings(conn, store):
    owner = owner_id(conn)
    cs = store.create_change_set("analyze", "ai", owner, None, "document.analyzed")
    store.add_change_item(cs, "document", 1, "title", None, "새 제목")
    store.record_usage(None, owner, "analyze", "m", 100, 20, 5, False)
    store.append_audit(AuditEntry("ai", owner, "owner", "owner", "document.analyzed", "document", 1, "t", {"k": 1}, cs))
    assert conn.execute("SELECT after #>> '{}' FROM change_items WHERE change_set_id = %s", (cs,)).fetchone()[0] == "새 제목"
    assert conn.execute("SELECT counted_tokens FROM ai_usage ORDER BY id DESC LIMIT 1").fetchone()[0] == 120
    assert conn.execute("SELECT actor_kind, detail->>'k' FROM audit_log WHERE change_set_id = %s",
                        (cs,)).fetchone() == ("ai", "1")
    assert store.account_login(owner) is not None and store.account_login(None) is None
    assert store.get_setting("nope", 5) == 5
    store.set_setting("ai.worker_state", {"token_present": True})
    assert store.get_setting("ai.worker_state") == {"token_present": True}
    assert store.increment_counter("docs_since_review_t") == 1
    assert store.increment_counter("docs_since_review_t") == 2
    store.delete_setting("docs_since_review_t")
    assert store.get_setting("docs_since_review_t") is None


def test_mark_analyze_waiting_only_touches_documents_with_a_waiting_analyze_job(conn, store, jobs):
    d1, _ = insert_document(conn, "기다림", "x", status="analyzing")
    d2, _ = insert_document(conn, "작업 없음", "y", status="analyzing")
    jobs.enqueue("analyze", "ai", {"document_id": d1}, document_id=d1)
    assert store.mark_analyze_waiting("ai.no_token") >= 1
    assert store.load_document(d1).status == "waiting_ai" and store.load_document(d1).status_detail == "ai.no_token"
    assert store.load_document(d2).status == "analyzing"


def test_job_store_enqueue_defer_fail_release(conn, jobs):
    owner = owner_id(conn)
    j = jobs.enqueue("answer", "ai", {"question": "q"}, priority=100, requested_by=owner)
    conn.execute("UPDATE jobs SET status = 'running', attempts = 1, locked_by = 'w' WHERE id = %s", (j,))
    assert jobs.has_pending("answer")
    jobs.defer(j, NOW - timedelta(minutes=1), waiting_quota=True, uncount_attempt=True, last_error="ai.quota: x",
               payload_patch={"_transient_retries": 1})
    v = jobs.get(j)
    assert (v.status, v.attempts, v.payload, v.last_error) == (
        "waiting_quota", 0, {"question": "q", "_transient_retries": 1}, "ai.quota: x")
    assert jobs.release_due(NOW) >= 1 and jobs.get(j).status == "queued"
    jobs.set_result(j, {"found": False, "answer": "", "citations": []})
    jobs.fail(j, "ai.timeout: x")
    v = jobs.get(j)
    assert v.status == "failed" and v.result["found"] is False and v.requested_by == owner
    assert jobs.owner_account_id() == owner and jobs.get(-1) is None


def test_for_update_serialises_two_writers(own_db_url):
    with psycopg.connect(own_db_url) as setup:
        d, _ = insert_document(setup, "잠금", "x")
        setup.commit()
    first = psycopg.connect(own_db_url)
    try:
        PgAnalysisStore(first).load_document(d, for_update=True)
        outcome = {}

        def second_writer():
            with psycopg.connect(own_db_url) as c:
                c.execute("SET lock_timeout = '300ms'")
                try:
                    PgAnalysisStore(c).load_document(d, for_update=True)
                    outcome["locked"] = False
                except psycopg.errors.LockNotAvailable:
                    outcome["locked"] = True

        t = threading.Thread(target=second_writer)
        t.start()
        t.join(5)
        assert outcome == {"locked": True}
    finally:
        first.rollback()
        first.close()


# --- 일의 순서를 진짜 데이터베이스로 ---

class FakeAi:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.requests = []

    def run(self, request):
        self.requests.append(request)
        return AiCallResult(self.answers.pop(0), AiUsage(10, 5, False), "fake", 1)


def uow_factory(url):
    return lambda: PostgresUnitOfWork(lambda: psycopg.connect(url), REPOSITORY_FACTORIES)


def test_analyze_end_to_end_on_postgres(own_db_url):
    with psycopg.connect(own_db_url) as c:
        owner = owner_id(c)
        d, _ = insert_document(c, "brand", "# 사례\n\n커피 회사 리브랜딩", ai_title=False, status="analyzing",
                               uploaded_by=owner)
        c.execute("UPDATE documents SET summary = '사람 요약', summary_locked = true WHERE id = %s", (d,))
        job = PgAiJobStore(c).enqueue("analyze", "ai", {"document_id": d}, requested_by=owner, document_id=d)
        c.execute("UPDATE jobs SET status = 'running', attempts = 1 WHERE id = %s", (job,))
        c.commit()
    answer = {"title": "리브랜딩 사례", "summary": "AI 요약", "keywords": ["브랜드"], "category_id": None,
              "new_category_path": ["브랜드 전략"], "new_category_description": "브랜드", "reason": "브랜드 이야기"}
    svc = AnalyzeDocument(uow_factory(own_db_url), FakeAi(answer), clock=lambda: NOW)
    assert svc.run(job, {"document_id": d}) == "done"
    with psycopg.connect(own_db_url) as c:
        row = c.execute("SELECT title, summary, status, row_version, category_id, category_by FROM documents"
                        " WHERE id = %s", (d,)).fetchone()
        assert row[0] == "리브랜딩 사례" and row[1] == "사람 요약" and row[2] == "done" and row[5] == "ai"
        cat = c.execute("SELECT name, slot_index, center_x, center_z, is_new FROM categories WHERE id = %s",
                        (row[4],)).fetchone()
        assert cat[0] == "브랜드 전략" and cat[4] is True
        assert (cat[2], 0.0, cat[3]) == pytest.approx(galaxy_layout.category_center(cat[1]))
        assert c.execute("SELECT count(*) FROM star_positions WHERE document_id = %s", (d,)).fetchone()[0] == 1
        assert c.execute("SELECT count(*) FROM audit_log WHERE target_id = %s AND action = 'document.analyzed'"
                         " AND actor_kind = 'ai'", (d,)).fetchone()[0] == 1
        reindex = c.execute("SELECT lane, payload->>'scope' FROM jobs WHERE kind = 'reindex' AND document_id = %s",
                            (d,)).fetchone()
        assert reindex == ("ingest", "meta")
        assert int(c.execute("SELECT value #>> '{}' FROM app_settings WHERE key = 'docs_since_review'")
                   .fetchone()[0]) >= 1
        assert c.execute("SELECT count(*) FROM ai_usage WHERE job_id = %s", (job,)).fetchone()[0] == 1


def test_review_answer_and_scheduler_end_to_end_on_postgres(own_db_url):
    with psycopg.connect(own_db_url) as c:
        owner = owner_id(c)
        a = insert_category(c, "여행기록", slot_index=50, center=(1.0, 0.0, 1.0))
        b = insert_category(c, "여행 기록", slot_index=51, center=(2.0, 0.0, 2.0))
        d, ids = insert_document(c, "제주 메모", "협재 해변을 걸었고 흑돼지 구이 집이 맛있었다", category_id=b)
        c.execute("INSERT INTO star_positions (document_id, x, y, z) VALUES (%s, 5, 5, 5)", (d,))
        review = PgAiJobStore(c).enqueue("category_review", "ai", {}, requested_by=owner)
        c.commit()
    factory = uow_factory(own_db_url)
    merge = {"actions": [{"type": "merge", "category_ids": [b], "into_id": a, "new_name": None, "reason": "같음"}]}
    assert ReviewCategories(factory, FakeAi(merge), clock=lambda: NOW).run(review, {}) == "done"
    with psycopg.connect(own_db_url) as c:
        assert c.execute("SELECT category_id FROM documents WHERE id = %s", (d,)).fetchone()[0] == a
        assert c.execute("SELECT merged_into_id FROM categories WHERE id = %s", (b,)).fetchone()[0] == a
        assert c.execute("SELECT x, y, z FROM star_positions WHERE document_id = %s", (d,)).fetchone() == (5, 5, 5)

    # 답변: 토큰 상태 -> 요청 -> 처리 -> 작업 보기
    ReportAiState(factory, clock=lambda: datetime.now(UTC), token_present=lambda: True).run()
    job = RequestAnswer(factory, clock=lambda: datetime.now(UTC)).run("흑돼지 구이 집")
    quote = "흑돼지 구이 집이 맛있었다"
    ai = FakeAi({"found": True, "answer": "맛있었다고 적혀 있습니다.", "citations": [{"chunk_id": ids[1], "quote": quote}]})
    search = SearchDocuments(factory, lambda: None)
    assert AnswerQuestion(factory, search, ai, clock=lambda: NOW).run(job, {}) == "done"
    view = GetJob(factory).run(job)
    assert view["kind"] == "answer" and view["result"] is None  # 아직 줄 처리기가 done으로 바꾸지 않았다
    with psycopg.connect(own_db_url) as c:
        c.execute("UPDATE jobs SET status = 'done' WHERE id = %s", (job,))
        c.commit()
    result = GetJob(factory).run(job)["result"]
    assert result["found"] is True and result["citations"][0]["document_id"] == d

    # 예약 고리: 계수기 10 -> 점검 하나
    with psycopg.connect(own_db_url) as c:
        c.execute("UPDATE jobs SET status = 'done' WHERE kind = 'category_review'")
        c.execute("INSERT INTO app_settings (key, value) VALUES ('docs_since_review', '12')"
                  " ON CONFLICT (key) DO UPDATE SET value = '12'")
        c.commit()
    assert CheckCategoryReview(factory).run() is True
    assert CheckCategoryReview(factory).run() is False
