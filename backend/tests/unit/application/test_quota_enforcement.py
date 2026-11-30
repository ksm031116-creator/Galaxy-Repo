"""토큰 한도 적용과 사용량 (AI03~AI07): 정리 작업, AI 답변 요청, 설정, 사용량 보기, 상태."""
from datetime import timedelta

import pytest

from app.application.analyze.analyze_document import AnalyzeDocument
from app.application.audit.writer import Actor
from app.application.documents.status import StatusQueries
from app.application.errors import AppError
from app.application.quota.service import QuotaService
from app.application.search.answers import AnswerQuestion, MemberAiDisabled, MemberQuotaExceeded, RequestAnswer
from app.application.search.search_documents import SearchDocuments
from app.domain import quota as quota_rules
from tests.unit.application.ai_fakes import (
    NOW, UNCAT, FakeAi, FakeAudit, MemoryAiJobs, MemoryAnalysisStore, MemoryUsageStore, MutableClock, cat, doc,
)
from tests.unit.application.search_fakes import FakeDoc, FakeUow, MemorySearchIndex

OWNER, KIM, LEE = 1, 2, 3
ROLES = {OWNER: "owner", KIM: "member", LEE: "member"}
LOGINS = {OWNER: "owner", KIM: "kim", LEE: "lee"}
GOOD = {"title": "제목", "summary": "요약", "keywords": ["a"], "category_id": 3, "new_category_path": None,
        "new_category_description": None, "reason": "브랜드 자료"}
RESET = quota_rules.next_reset(NOW)  # NOW = 한국 시간 21:00, 다음 자정은 15:00 UTC


def used(store, account, tokens, at=NOW):
    store.usage.append(dict(account_id=account, input_tokens=tokens, output_tokens=0, at=at))


class Env:
    def __init__(self, requester=KIM, uploader=KIM, settings=None, payload=None, markdown=None):
        self.store = MemoryAnalysisStore()
        self.store.logins = dict(LOGINS)
        self.store.docs[10] = doc(uploaded_by=uploader, **({"markdown": markdown} if markdown is not None else {}))
        for c in [cat(UNCAT, "미분류"), cat(3, "브랜드", slot=1)]:
            self.store.categories[c.id] = c
        self.store.settings.update(settings or {})
        self.jobs = MemoryAiJobs(owner=OWNER)
        self.jobs.add(50, "analyze", payload={"document_id": 10, **(payload or {})}, requested_by=requester,
                      document_id=10)
        self.audit = FakeAudit()
        self.usage = MemoryUsageStore(self.store, ROLES, LOGINS)
        self.uow = FakeUow(analysis_store=self.store, ai_jobs=self.jobs, usage=self.usage, audit=self.audit)
        self.clock = MutableClock(NOW)
        self.quota = QuotaService(lambda: self.uow, self.clock)
        self.ai = FakeAi(GOOD, GOOD, GOOD)
        self.svc = AnalyzeDocument(lambda: self.uow, self.ai, clock=self.clock, quota=self.quota,
                                   marker_factory=lambda: "f00dfeedcafe0001")

    def run(self):
        return self.svc.run(50, {"document_id": 10})


# --- 사용량 기록 ---

def test_usage_row_belongs_to_the_requesting_account_and_counts_input_plus_output():
    env = Env(requester=KIM)
    assert env.run() == "done"
    row = env.store.usage[0]
    assert row["account_id"] == KIM and row["input_tokens"] + row["output_tokens"] == 120 and row["at"] == NOW
    assert env.usage.used_by_account(KIM, quota_rules.day_start(NOW), RESET) == 120


# --- 정리 작업 한도 ---

def test_member_one_token_below_the_limit_still_runs():
    env = Env()
    used(env.store, KIM, 149_999)
    assert env.run() == "done"


def test_member_exactly_at_the_limit_waits_with_ai_quota_until_the_next_reset():
    env = Env()
    used(env.store, KIM, 150_000)
    assert env.run() == "deferred"
    d = env.store.docs[10]
    assert (d.status, d.status_detail) == ("waiting_ai", "ai.quota")
    deferred = env.jobs.deferred[0]
    assert deferred["waiting_quota"] and deferred["uncount"] and deferred["run_after"] == RESET
    assert deferred["last_error"].startswith("ai.quota")
    assert env.ai.requests == []  # Claude를 부르지 않았다


def test_member_one_token_over_waits():
    env = Env()
    used(env.store, KIM, 150_001)
    assert env.run() == "deferred" and env.store.docs[10].status_detail == "ai.quota"


def test_team_limit_reached_by_another_member_blocks_a_member_with_room():
    env = Env(requester=KIM)
    used(env.store, LEE, 400_000)
    used(env.store, KIM, 10)
    assert env.run() == "deferred" and env.store.docs[10].status_detail == "ai.quota"


def test_owner_usage_does_not_count_toward_the_team_total():
    env = Env(requester=KIM)
    used(env.store, OWNER, 900_000)
    assert env.run() == "done"


def test_switch_off_waits_with_member_disabled_then_on_again_runs():
    env = Env(settings={"member_ai_enabled": False})
    assert env.run() == "deferred"
    assert (env.store.docs[10].status, env.store.docs[10].status_detail) == ("waiting_ai", "ai.member_disabled")
    assert env.jobs.deferred[0]["last_error"].startswith("ai.member_disabled")
    # 소유자가 다시 켜면 기다리던 작업이 바로 풀린다
    owner = Actor("user", OWNER, "owner", role="owner")
    env.quota.patch_settings(owner, {"member_ai_enabled": True})
    assert env.jobs.jobs[50].status == "queued"
    assert env.run() == "done" and env.store.docs[10].status == "done"


def test_day_rollover_in_korea_time_lets_the_waiting_job_run():
    env = Env()
    used(env.store, KIM, 150_000)
    env.run()
    env.clock.now = RESET - timedelta(seconds=1)  # 아직 23:59:59
    assert env.jobs.release_waiting_due(env.clock()) == 0
    assert env.run() == "deferred"
    env.clock.now = RESET  # 00:00:00 KST
    assert env.jobs.release_waiting_due(env.clock()) == 1
    assert env.run() == "done"
    assert env.store.docs[10].status == "done"
    assert env.store.usage[-1]["account_id"] == KIM and env.store.usage[-1]["at"] == RESET


def test_owner_is_never_limited_even_with_everything_off_and_huge_usage():
    env = Env(requester=OWNER, uploader=OWNER, settings={"member_ai_enabled": False})
    used(env.store, OWNER, 10**9)
    assert env.run() == "done"


def test_owner_processing_a_members_document_counts_for_the_owner_and_is_logged_on_behalf():
    env = Env(requester=OWNER, uploader=KIM, payload={"reanalyze": True, "on_behalf_of_account_id": KIM},
              settings={"member_ai_enabled": False})
    used(env.store, KIM, 150_000)
    env.store.docs[10] = doc(uploaded_by=KIM, status="waiting_ai", status_detail="ai.quota")
    assert env.run() == "done"
    assert env.store.usage[-1]["account_id"] == OWNER
    entry = next(a for a in env.store.audit if a.action == "document.analyzed")
    assert (entry.actor_login_id, entry.on_behalf_of) == ("owner", "kim")
    assert entry.detail["on_behalf"] is True and entry.detail["processed_by"] == "owner"


def test_stale_waiting_job_is_skipped_once_the_owner_has_processed_the_document():
    env = Env()
    env.store.docs[10] = doc(uploaded_by=KIM, status="done")
    assert env.run() == "skipped" and env.ai.requests == []


def test_blocked_job_does_not_use_up_attempts():
    env = Env()
    used(env.store, KIM, 150_000)
    env.jobs.jobs[50] = env.jobs.jobs[50].__class__(50, "analyze", "ai", "running", 2, {"document_id": 10}, None,
                                                    None, KIM, 10)
    env.run()
    assert env.jobs.deferred[0]["uncount"] is True


# --- 요청 한 번의 크기 ---

def test_member_request_is_cut_to_fit_the_per_request_limit_and_marked_partial():
    env = Env(settings={"per_request_tokens": 3_000, "member_daily_tokens": 3_000}, markdown="가" * 15_000)
    assert env.run() == "done"
    sent = env.ai.requests[0]
    assert quota_rules.estimate_tokens(len(sent.system_prompt) + len(sent.input_text)) <= 3_000
    assert env.store.docs[10].partial_summary is True


def test_owner_request_is_not_cut_by_the_per_request_limit():
    env = Env(requester=OWNER, uploader=OWNER, settings={"per_request_tokens": 3_000}, markdown="가" * 15_000)
    env.run()
    assert "가" * 15_000 in env.ai.requests[0].input_text and env.store.docs[10].partial_summary is False


def test_member_request_under_the_limit_is_sent_whole():
    env = Env(markdown="가" * 500)
    env.run()
    assert "가" * 500 in env.ai.requests[0].input_text and env.store.docs[10].partial_summary is False


# --- AI 답변 요청 ---

def request_env(settings=None):
    store = MemoryAnalysisStore()
    store.settings.update({"ai.token_present": True, **(settings or {})})
    jobs = MemoryAiJobs(owner=OWNER)
    usage = MemoryUsageStore(store, ROLES, LOGINS)
    uow = FakeUow(analysis_store=store, ai_jobs=jobs, usage=usage)
    quota = QuotaService(lambda: uow, MutableClock(NOW))
    return RequestAnswer(lambda: uow, clock=lambda: NOW, quota=quota), store, jobs


def member(i=KIM):
    return Actor("user", i, LOGINS[i], role="member")


def test_member_answer_request_is_attributed_to_the_asker():
    svc, _, jobs = request_env()
    svc.run("질문", member())
    assert jobs.enqueued[0]["requested_by"] == KIM


def test_member_over_the_limit_is_refused_immediately_and_nothing_is_queued():
    svc, store, jobs = request_env()
    used(store, KIM, 150_000)
    with pytest.raises(MemberQuotaExceeded):
        svc.run("질문", member())
    assert jobs.enqueued == []


def test_member_one_below_the_limit_may_ask():
    svc, store, jobs = request_env()
    used(store, KIM, 149_999)
    assert svc.run("질문", member())


def test_member_answer_is_refused_when_member_ai_is_off_and_allowed_again_when_on():
    svc, store, jobs = request_env({"member_ai_enabled": False})
    with pytest.raises(MemberAiDisabled):
        svc.run("질문", member())
    store.settings["member_ai_enabled"] = True
    assert svc.run("질문", member())


def test_owner_answer_is_never_refused_and_is_attributed_to_the_owner():
    svc, store, jobs = request_env({"member_ai_enabled": False})
    used(store, OWNER, 10**9)
    svc.run("질문", Actor("user", OWNER, "owner", role="owner"))
    assert jobs.enqueued[0]["requested_by"] == OWNER


DOCS = [FakeDoc(1, "중고차 구매 요령", "# 서류\n\n성능 점검 기록부와 사고 이력을 꼭 본다. 시운전으로 소음을 확인한다.")]


def answer_worker(requester, settings=None, per_request=None):
    index = MemorySearchIndex(DOCS)
    store = MemoryAnalysisStore()
    store.settings.update(settings or {})
    chunk = next(c for c in index.chunks if c.document_id == 1 and c.ord == 1)
    jobs = MemoryAiJobs(owner=OWNER)
    jobs.add(90, "answer", payload={"question": "중고차 서류"}, requested_by=requester)
    usage = MemoryUsageStore(store, ROLES, LOGINS)
    uow = FakeUow(search_index=index, analysis_store=store, ai_jobs=jobs, usage=usage)
    clock = MutableClock(NOW)
    ai = FakeAi({"found": True, "answer": "점검 기록부", "citations": [
        {"chunk_id": chunk.chunk_id, "quote": "성능 점검 기록부와 사고 이력을 꼭 본다"}]})
    svc = AnswerQuestion(lambda: uow, SearchDocuments(lambda: uow, lambda: None), ai, clock=clock,
                         quota=QuotaService(lambda: uow, clock))
    return svc, store, jobs, ai


def test_answer_worker_records_usage_for_the_asker():
    svc, store, jobs, _ = answer_worker(LEE)
    assert svc.run(90, {"question": "중고차 서류"}) == "done"
    assert store.usage[0]["account_id"] == LEE and store.usage[0]["at"] == NOW


def test_answer_that_hits_the_limit_after_queueing_fails_with_a_code_and_does_not_call_claude():
    svc, store, jobs, ai = answer_worker(KIM)
    used(store, KIM, 150_000)
    assert svc.run(90, {"question": "중고차 서류"}) == "failed"
    assert jobs.failed[0][1].startswith("ai.quota_exceeded") and ai.requests == []


# --- 설정과 사용량 보기 ---

def service_env():
    store = MemoryAnalysisStore()
    jobs = MemoryAiJobs(owner=OWNER)
    audit = FakeAudit()
    usage = MemoryUsageStore(store, ROLES, LOGINS)
    uow = FakeUow(analysis_store=store, ai_jobs=jobs, usage=usage, audit=audit)
    return QuotaService(lambda: uow, MutableClock(NOW)), store, audit


OWNER_ACTOR = Actor("user", OWNER, "owner", role="owner")


def test_settings_default_values_for_the_owner():
    svc, _, _ = service_env()
    assert svc.get_settings(OWNER_ACTOR) == {"member_ai_enabled": True, "member_daily_tokens": 150000,
                                             "team_daily_tokens": 400000, "per_request_tokens": 40000}


def test_members_cannot_read_or_change_settings():
    svc, _, audit = service_env()
    for call in (lambda: svc.get_settings(member()), lambda: svc.patch_settings(member(), {"member_ai_enabled": False})):
        with pytest.raises(AppError) as exc:
            call()
        assert exc.value.code == "auth.forbidden"
    assert audit.rows == []


def test_patch_saves_only_the_sent_fields_and_logs_before_and_after():
    svc, store, audit = service_env()
    out = svc.patch_settings(OWNER_ACTOR, {"member_daily_tokens": 100_000})
    assert out["member_daily_tokens"] == 100_000 and out["team_daily_tokens"] == 400_000
    assert store.settings == {"member_daily_tokens": 100_000}
    row = audit.rows[0]
    assert row["action"] == "settings.changed" and row["actor_login_id"] == "owner"
    assert row["detail"]["before"]["member_daily_tokens"] == 150_000
    assert row["detail"]["after"]["member_daily_tokens"] == 100_000


def test_invalid_patch_names_the_field_and_changes_nothing():
    svc, store, audit = service_env()
    with pytest.raises(AppError) as exc:
        svc.patch_settings(OWNER_ACTOR, {"per_request_tokens": 150_001})
    assert exc.value.code == "input.invalid" and exc.value.detail == {"field": "per_request_tokens"}
    assert store.settings == {} and audit.rows == []


def test_patch_without_a_real_change_writes_no_log():
    svc, _, audit = service_env()
    svc.patch_settings(OWNER_ACTOR, {"member_ai_enabled": True})
    assert audit.rows == []


def test_usage_report_for_a_member_has_no_team_or_by_account():
    svc, store, _ = service_env()
    used(store, KIM, 42_000)
    used(store, KIM, 5_000, at=NOW - timedelta(days=1))  # 어제 것은 오늘에 안 센다
    out = svc.usage_report(member())
    assert out == {"me": {"used_today": 42_000, "limit_per_day": 150_000, "remaining": 108_000, "unlimited": False},
                   "team": None, "by_account": None}


def test_usage_report_remaining_never_goes_below_zero():
    svc, store, _ = service_env()
    used(store, KIM, 200_000)
    assert svc.usage_report(member())["me"]["remaining"] == 0


def test_usage_report_for_the_owner_has_team_and_today_and_week_per_account():
    svc, store, _ = service_env()
    used(store, KIM, 42_000)
    used(store, LEE, 48_000)
    used(store, KIM, 138_000, at=NOW - timedelta(days=1))  # 같은 주(NOW는 월요일 아님: 11/30 월요일 21시)
    out = svc.usage_report(OWNER_ACTOR)
    assert out["me"] == {"used_today": 0, "limit_per_day": None, "remaining": None, "unlimited": True}
    assert out["team"] == {"used_today": 90_000, "limit_per_day": 400_000}
    kim = next(r for r in out["by_account"] if r["account"]["login_id"] == "kim")
    assert kim["used_today"] == 42_000
    assert kim["used_week"] == 42_000  # 11/30은 월요일이라 어제(일요일) 것은 지난 주다


def test_usage_week_includes_earlier_days_of_the_same_week():
    svc, store, _ = service_env()
    svc._clock.now = NOW + timedelta(days=2)  # 수요일
    used(store, KIM, 7_000, at=NOW)
    used(store, KIM, 3_000, at=NOW + timedelta(days=2))
    kim = next(r for r in svc.usage_report(OWNER_ACTOR)["by_account"] if r["account"]["login_id"] == "kim")
    assert (kim["used_today"], kim["used_week"]) == (3_000, 10_000)


# --- 상태 ---

class _Settings:
    def __init__(self, values):
        self.values = values

    def get(self, key):
        return self.values.get(key)


class _Jobs:
    def queue_counts(self):
        return {"ingest": 0, "ai": 0}


class _Docs:
    def counts(self):
        return {"total": 0, "processing": 0, "failed": 0}


def status_for(actor, settings=None, used_tokens=0):
    store = MemoryAnalysisStore()
    store.settings.update(settings or {})
    used(store, KIM, used_tokens)
    uow = FakeUow(analysis_store=store, usage=MemoryUsageStore(store, ROLES, LOGINS),
                  settings_read=_Settings({"ai.token_present": True}), jobs=_Jobs(), documents=_Docs())
    quota = QuotaService(lambda: uow, MutableClock(NOW))
    return StatusQueries(lambda: uow, now=lambda: NOW, quota=quota).get(actor)["ai"]


def test_status_for_a_member_reports_the_reason():
    assert status_for(member(), {"member_ai_enabled": False}) == {"available": False, "reason": "ai.member_disabled"}
    assert status_for(member(), used_tokens=150_000) == {"available": False, "reason": "ai.quota"}
    assert status_for(member(), used_tokens=149_999) == {"available": True, "reason": None}


def test_status_for_the_owner_ignores_member_limits():
    assert status_for(OWNER_ACTOR, {"member_ai_enabled": False}, used_tokens=999_999) == {
        "available": True, "reason": None}
