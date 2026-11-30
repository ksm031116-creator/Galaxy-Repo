import pytest

from app.domain.document_status import (
    MAX_ATTEMPTS,
    DocumentStatus as S,
    InvalidTransition,
    JobStatus as J,
    allowed_next,
    assert_transition,
    can_transition,
    can_transition_job,
    final_status,
    is_searchable,
    on_pick,
    retry_delay_seconds,
)


def test_eight_states():
    assert {s.value for s in S} == {
        "queued", "converting", "indexing", "analyzing",
        "waiting_ai", "done", "convert_failed", "ai_failed",
    }


def test_happy_path():
    path = [S.QUEUED, S.CONVERTING, S.INDEXING, S.ANALYZING, S.DONE]
    for a, b in zip(path, path[1:]):
        assert can_transition(a, b)


def test_convert_failed_still_goes_through_indexing_and_analysis():
    assert can_transition(S.CONVERTING, S.INDEXING)
    assert can_transition(S.INDEXING, S.ANALYZING)
    assert can_transition(S.ANALYZING, S.CONVERT_FAILED)
    assert final_status(convert_failed=True, ai_failed=False) is S.CONVERT_FAILED
    assert final_status(convert_failed=True, ai_failed=True) is S.CONVERT_FAILED


def test_final_status_other_cases():
    assert final_status(convert_failed=False, ai_failed=False) is S.DONE
    assert final_status(convert_failed=False, ai_failed=True) is S.AI_FAILED


def test_waiting_ai_roundtrip():
    assert can_transition(S.ANALYZING, S.WAITING_AI)
    assert can_transition(S.WAITING_AI, S.ANALYZING)


def test_retry_analysis_from_failed_and_done():
    assert can_transition(S.AI_FAILED, S.ANALYZING)
    assert can_transition(S.DONE, S.ANALYZING)
    assert can_transition(S.CONVERT_FAILED, S.QUEUED)


@pytest.mark.parametrize(
    "a,b",
    [(S.QUEUED, S.DONE), (S.QUEUED, S.ANALYZING), (S.CONVERTING, S.DONE),
     (S.DONE, S.CONVERTING), (S.DONE, S.DONE), (S.ANALYZING, S.QUEUED),
     (S.QUEUED, S.INDEXING)],
)
def test_forbidden_transitions(a, b):
    assert not can_transition(a, b)
    with pytest.raises(InvalidTransition):
        assert_transition(a, b)


def test_assert_transition_ok_returns_none():
    assert assert_transition(S.QUEUED, S.CONVERTING) is None


def test_allowed_next_is_frozenset_for_every_state():
    for s in S:
        assert isinstance(allowed_next(s), frozenset)


def test_searchable():
    assert not is_searchable(S.QUEUED)
    assert not is_searchable(S.CONVERTING)
    assert not is_searchable(S.INDEXING)
    for s in (S.ANALYZING, S.WAITING_AI, S.DONE, S.CONVERT_FAILED, S.AI_FAILED):
        assert is_searchable(s)


# ---- jobs ----


def test_job_transitions():
    assert can_transition_job(J.QUEUED, J.RUNNING)
    assert can_transition_job(J.RUNNING, J.DONE)
    assert can_transition_job(J.RUNNING, J.FAILED)
    assert can_transition_job(J.RUNNING, J.QUEUED)
    assert can_transition_job(J.RUNNING, J.WAITING_QUOTA)
    assert can_transition_job(J.WAITING_QUOTA, J.QUEUED)
    assert can_transition_job(J.FAILED, J.QUEUED)
    assert not can_transition_job(J.DONE, J.QUEUED)
    assert not can_transition_job(J.QUEUED, J.DONE)


def test_pick_increments_attempts_and_allows_up_to_three_runs():
    assert MAX_ATTEMPTS == 3
    r = on_pick(0)
    assert (r.attempts, r.should_run) == (1, True)
    assert on_pick(2).should_run is True
    assert on_pick(2).attempts == 3


def test_pick_over_three_attempts_fails_without_running():
    r = on_pick(3)
    assert r.attempts == 4
    assert r.should_run is False
    assert r.status is J.FAILED


def test_pick_negative_attempts_rejected():
    with pytest.raises(ValueError):
        on_pick(-1)


def test_ingest_retry_delays():
    assert retry_delay_seconds(1) == 30
    assert retry_delay_seconds(2) == 120
    assert retry_delay_seconds(3) is None
    with pytest.raises(ValueError):
        retry_delay_seconds(0)


def _walk(path):
    for a, b in zip(path, path[1:]):
        assert can_transition(a, b), f"{a.value} -> {b.value}"


def test_retry_sequence_after_failed_conversion_attempts():
    # 변환 실패 -> 30초 뒤 재시도 -> 다시 실패 -> 120초 뒤 재시도 -> 성공
    _walk([S.QUEUED, S.CONVERTING, S.CONVERTING, S.CONVERTING, S.INDEXING, S.ANALYZING, S.DONE])


def test_retry_when_job_requeued_while_converting_or_indexing():
    _walk([S.QUEUED, S.CONVERTING, S.QUEUED, S.CONVERTING])
    _walk([S.QUEUED, S.CONVERTING, S.INDEXING, S.QUEUED, S.CONVERTING, S.INDEXING])


def test_restart_recovery_requeues_running_jobs():
    for stuck in (S.CONVERTING, S.INDEXING):
        assert can_transition(stuck, S.QUEUED)
    assert can_transition(S.INDEXING, S.CONVERTING)


def test_job_given_up_without_running_fails_the_document():
    assert can_transition(S.QUEUED, S.CONVERT_FAILED)
    assert can_transition(S.CONVERTING, S.CONVERT_FAILED)
    assert can_transition(S.INDEXING, S.CONVERT_FAILED)
