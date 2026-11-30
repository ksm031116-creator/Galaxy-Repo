"""예약 고리(1분마다)에서 도는 AI 줄 일 (설계 §5.1 "예약 고리" 1·3, §6.4).

- CheckCategoryReview: `docs_since_review`가 10 이상이고 기다리는 점검이 없으면 하나 넣고 0으로 되돌린다.
- ReleaseAiWaits: run_after가 지난 waiting_quota AI 작업을 queued로, 지난 `ai_paused_until`은 지운다.
- ReportAiState: worker에 토큰이 있는지를 `ai.worker_state`에 적는다(api는 토큰을 모르므로 이것을 본다).
  토큰이 없으면 analyze를 기다리는 자료를 `waiting_ai` + `ai.no_token`으로 둔다. 토큰이 생기면
  "토큰 없음" 때문의 멈춤만 푼다.
"""
from collections.abc import Callable
from datetime import datetime

from app.application.analyze.ai_lane import PAUSE_KEY, PAUSE_REASON_KEY, parse_time
from app.application.ports.ai_jobs import PRIORITY_REVIEW

REVIEW_THRESHOLD = 10
REVIEW_COUNTER_KEY = "docs_since_review"
WORKER_STATE_KEY = "ai.worker_state"
NO_TOKEN = "ai.no_token"


class CheckCategoryReview:
    def __init__(self, uow_factory: Callable[[], object], threshold: int = REVIEW_THRESHOLD) -> None:
        self._uow_factory = uow_factory
        self._threshold = threshold

    def run(self) -> bool:
        with self._uow_factory() as uow:
            store, jobs = uow.analysis_store, uow.ai_jobs
            count = int(store.get_setting(REVIEW_COUNTER_KEY, 0) or 0)
            if count < self._threshold or jobs.has_pending("category_review"):
                return False
            jobs.enqueue("category_review", "ai", {}, priority=PRIORITY_REVIEW,
                         requested_by=jobs.owner_account_id())
            store.set_setting(REVIEW_COUNTER_KEY, 0)
            return True


class ReleaseAiWaits:
    def __init__(self, uow_factory: Callable[[], object], clock: Callable[[], datetime]) -> None:
        self._uow_factory = uow_factory
        self._clock = clock

    def run(self) -> int:
        now = self._clock()
        with self._uow_factory() as uow:
            store = uow.analysis_store
            until = parse_time(store.get_setting(PAUSE_KEY))
            if store.get_setting(PAUSE_KEY) is not None and (until is None or until <= now):
                store.delete_setting(PAUSE_KEY)
                store.delete_setting(PAUSE_REASON_KEY)
            return uow.ai_jobs.release_due(now)


class ReportAiState:
    def __init__(self, uow_factory: Callable[[], object], clock: Callable[[], datetime],
                 token_present: Callable[[], bool]) -> None:
        self._uow_factory = uow_factory
        self._clock = clock
        self._token_present = token_present

    def run(self) -> None:
        present = bool(self._token_present())
        with self._uow_factory() as uow:
            store = uow.analysis_store
            store.set_setting(WORKER_STATE_KEY, {"token_present": present, "at": self._clock().isoformat()})
            if not present:
                store.mark_analyze_waiting(NO_TOKEN)
            elif store.get_setting(PAUSE_REASON_KEY) == NO_TOKEN:
                store.delete_setting(PAUSE_KEY)
                store.delete_setting(PAUSE_REASON_KEY)
