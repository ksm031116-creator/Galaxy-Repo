"""카테고리 자동 관리와 예약 고리 (FR17, 설계 §5.1 예약 고리, §5.3)."""
from datetime import timedelta

from app.application.analyze.category_review import ReviewCategories
from app.application.analyze.scheduled import CheckCategoryReview, ReleaseAiWaits, ReportAiState
from app.application.ports.ai_jobs import PRIORITY_REVIEW
from app.application.ports.ai_runner import CATEGORY_REVIEW, AiQuotaExceeded, AiTimeout
from tests.unit.application.ai_fakes import NOW, UNCAT, FakeAi, MemoryAiJobs, MemoryAnalysisStore, cat, doc
from tests.unit.application.search_fakes import FakeUow


def setup(answers, attempts=1, cats=None):
    store = MemoryAnalysisStore()
    for c in cats or [cat(UNCAT, "미분류"), cat(3, "브랜드", slot=1, document_count=4, sample_titles=("로고",)),
                      cat(4, "브랜딩", slot=2), cat(5, "여행", slot=3), cat(6, "요리", slot=4)]:
        store.categories[c.id] = c
    store.members = {4: [(21, "브랜딩 문서"), (22, "또 다른 문서")], 5: [(31, "제주")]}
    store.stars = {21: (1.0, 2.0, 3.0), 22: (4.0, 5.0, 6.0)}
    jobs = MemoryAiJobs()
    jobs.add(60, "category_review", attempts=attempts, requested_by=7)
    uow = FakeUow(analysis_store=store, ai_jobs=jobs)
    ai = FakeAi(*answers)
    svc = ReviewCategories(lambda: uow, ai, clock=lambda: NOW, marker_factory=lambda: "abcd1234abcd1234")
    return svc, store, jobs, ai


MERGE = {"actions": [{"type": "merge", "category_ids": [4], "into_id": 3, "new_name": None, "into": None,
                      "reason": "같은 뜻"}]}


def test_merge_moves_documents_keeps_stars_and_records_one_change_set():
    svc, store, _, ai = setup([MERGE])
    assert svc.run(60, {}) == "done"
    assert store.members[3] == [(21, "브랜딩 문서"), (22, "또 다른 문서")]
    assert store.merged == {4: 3}
    assert store.stars == {21: (1.0, 2.0, 3.0), 22: (4.0, 5.0, 6.0)}  # 별은 움직이지 않는다
    assert len(store.change_sets) == 1 and store.change_sets[0][0] == "category_review"
    moved_items = [i for i in store.change_items if i[1] == "document"]
    assert [(i[2], i[4], i[5]) for i in moved_items] == [(21, 4, 3), (22, 4, 3)]
    merged = [a for a in store.audit if a.action == "category.merged"]
    assert merged[0].actor_kind == "ai" and merged[0].target_id == 4 and merged[0].detail["into_id"] == 3
    assert ai.requests[0].purpose == CATEGORY_REVIEW
    assert store.usage[0]["purpose"] == "category_review"


def test_category_with_locked_documents_is_not_removed():
    svc, store, _, _ = setup([MERGE])
    store.locked_docs = {4: [(23, "잠긴 문서")]}
    svc.run(60, {})
    assert 4 not in store.merged  # 잠긴 자료가 남아 있으니 없애지 않는다
    assert store.members[3] == [(21, "브랜딩 문서"), (22, "또 다른 문서")]
    merged = [a for a in store.audit if a.action == "category.merged"][0]
    assert merged.detail["kept_locked"] == 1


def test_rename_changes_only_the_name():
    answer = {"actions": [{"type": "rename", "category_ids": [5], "into_id": None, "new_name": "국내 여행",
                           "reason": "더 정확"}]}
    svc, store, _, _ = setup([answer])
    svc.run(60, {})
    assert store.categories[5].name == "국내 여행" and store.members[5] == [(31, "제주")]
    renamed = [a for a in store.audit if a.action == "category.renamed"][0]
    assert renamed.detail == {"before": "여행", "after": "국내 여행", "reason": "더 정확"}


def test_invalid_proposals_are_dropped_and_nothing_changes():
    answer = {"actions": [
        {"type": "merge", "category_ids": [1], "into_id": 3},
        {"type": "merge", "category_ids": [999], "into_id": 3},
        {"type": "rename", "category_ids": [1], "new_name": "기타"},
        {"type": "split", "category_ids": [3]},
    ]}
    svc, store, _, _ = setup([answer])
    assert svc.run(60, {}) == "done"
    assert store.merged == {} and store.change_sets == [] and store.audit == []


def test_category_list_is_sent_as_data_without_uncategorized():
    svc, _, _, ai = setup([{"actions": []}])
    svc.run(60, {})
    sent = ai.requests[0].input_text
    assert '"name": "브랜드"' in sent and '"document_count": 4' in sent and "로고" in sent
    assert "미분류" not in sent and "<<<DATA abcd1234abcd1234>>>" in sent


def test_fewer_than_two_categories_skips_claude():
    svc, _, _, ai = setup([], cats=[cat(UNCAT, "미분류"), cat(3, "브랜드", slot=1)])
    assert svc.run(60, {}) == "done" and ai.requests == []


def test_quota_defers_review():
    svc, _, jobs, _ = setup([AiQuotaExceeded("limit")])
    assert svc.run(60, {}) == "deferred" and jobs.deferred[0]["waiting_quota"]


def test_second_timeout_fails_review():
    svc, store, jobs, _ = setup([AiTimeout("x")], attempts=2)
    assert svc.run(60, {}) == "failed" and jobs.failed and store.merged == {}


# --- 예약 고리 ---

def scheduled_setup(settings=None):
    store = MemoryAnalysisStore()
    store.settings.update(settings or {})
    jobs = MemoryAiJobs()
    return FakeUow(analysis_store=store, ai_jobs=jobs), store, jobs


def test_review_is_scheduled_at_ten_and_counter_resets():
    uow, store, jobs = scheduled_setup({"docs_since_review": 10})
    assert CheckCategoryReview(lambda: uow).run() is True
    assert jobs.enqueued[0]["kind"] == "category_review" and jobs.enqueued[0]["lane"] == "ai"
    assert jobs.enqueued[0]["priority"] == PRIORITY_REVIEW and jobs.enqueued[0]["requested_by"] == 7
    assert store.settings["docs_since_review"] == 0


def test_review_is_not_scheduled_below_ten_or_when_one_is_waiting():
    uow, store, jobs = scheduled_setup({"docs_since_review": 9})
    assert CheckCategoryReview(lambda: uow).run() is False and jobs.enqueued == []
    uow, store, jobs = scheduled_setup({"docs_since_review": 15})
    jobs.add(1, "category_review", status="queued")
    assert CheckCategoryReview(lambda: uow).run() is False and store.settings["docs_since_review"] == 15


def test_release_requeues_waiting_jobs_and_clears_expired_pause():
    uow, store, jobs = scheduled_setup({"ai_paused_until": (NOW - timedelta(seconds=1)).isoformat(),
                                        "ai.pause_reason": "ai.quota"})
    jobs.add(1, "analyze", status="waiting_quota")
    assert ReleaseAiWaits(lambda: uow, clock=lambda: NOW).run() == 1
    assert "ai_paused_until" not in store.settings and "ai.pause_reason" not in store.settings


def test_release_keeps_a_pause_that_is_still_running():
    until = (NOW + timedelta(minutes=3)).isoformat()
    uow, store, _ = scheduled_setup({"ai_paused_until": until})
    ReleaseAiWaits(lambda: uow, clock=lambda: NOW).run()
    assert store.settings["ai_paused_until"] == until


def test_report_without_token_marks_waiting_documents():
    uow, store, _ = scheduled_setup()
    store.docs[10] = doc()
    ReportAiState(lambda: uow, clock=lambda: NOW, token_present=lambda: False).run()
    assert store.settings["ai.worker_state"] == {"token_present": False, "at": NOW.isoformat()}
    assert store.docs[10].status == "waiting_ai" and store.docs[10].status_detail == "ai.no_token"


def test_report_with_token_clears_a_no_token_pause_only():
    uow, store, _ = scheduled_setup({"ai_paused_until": (NOW + timedelta(minutes=9)).isoformat(),
                                     "ai.pause_reason": "ai.no_token"})
    store.docs[10] = doc()
    ReportAiState(lambda: uow, clock=lambda: NOW, token_present=lambda: True).run()
    assert store.settings["ai.worker_state"]["token_present"] is True
    assert "ai_paused_until" not in store.settings and store.docs[10].status == "analyzing"
    uow, store, _ = scheduled_setup({"ai_paused_until": "x", "ai.pause_reason": "ai.quota"})
    ReportAiState(lambda: uow, clock=lambda: NOW, token_present=lambda: True).run()
    assert store.settings["ai.pause_reason"] == "ai.quota"
