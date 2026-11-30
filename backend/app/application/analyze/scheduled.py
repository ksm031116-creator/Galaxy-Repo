"""예약 고리(1분마다)에서 도는 AI 줄 일 (설계 §5.1 "예약 고리" 1).

- CheckCategoryReview: `docs_since_review`가 10 이상이고 기다리는 점검이 없으면 하나 넣고 0으로 되돌린다.

한도 대기 풀기(waiting_quota -> queued, 지난 `ai_paused_until` 지우기)와 토큰 유무 알리기(`ai.token_present`)는
변환 줄의 예약 일(adapters/inbound/worker/ingest_jobs.py) 하나만 한다. 두 작업 줄을 합칠 때 하나로 정리했다.
"""
from collections.abc import Callable

from app.application.ports.ai_jobs import PRIORITY_REVIEW

REVIEW_THRESHOLD = 10
REVIEW_COUNTER_KEY = "docs_since_review"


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
