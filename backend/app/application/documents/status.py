"""GET /api/status. api 는 Claude 토큰을 모르므로(설계 §6.1) worker 가 적어 둔 설정 값을 읽는다.

app_settings 키:
- `ai.token_present` (worker 가 1분마다 갱신, true/false)
- `ai_paused_until` (AI 줄 담당이 한도 때문에 멈출 때 적는 ISO 시각, 선택)
- `ai_paused_reason` (선택, 기본 `ai.quota`)
"""
from collections.abc import Callable
from datetime import datetime, timezone


class StatusQueries:
    def __init__(self, uow_factory: Callable, now: Callable[[], datetime] | None = None, quota=None) -> None:
        self._uow = uow_factory
        self._now = now or (lambda: datetime.now(timezone.utc))
        self._quota = quota  # 팀원이 한도·꺼짐 때문에 AI를 못 쓰는지 알려 준다(block_reason). 없으면 보지 않는다

    def get(self, actor=None) -> dict:
        with self._uow() as uow:
            token = uow.settings_read.get("ai.token_present")
            paused = uow.settings_read.get("ai_paused_until")
            reason = uow.settings_read.get("ai_paused_reason")
            queue = uow.jobs.queue_counts()
            docs = uow.documents.counts()
        ai_reason = None
        if token is not True:
            ai_reason = "ai.no_token"
        elif _is_future(paused, self._now()):
            ai_reason = reason if isinstance(reason, str) else "ai.quota"
        elif self._quota is not None:
            ai_reason = self._quota.block_reason(actor)
        return {
            "ai": {"available": ai_reason is None, "reason": ai_reason},
            "queue": {"ingest": queue.get("ingest", 0), "ai": queue.get("ai", 0)},
            "documents": docs,
        }


def _is_future(value, now: datetime) -> bool:
    if not isinstance(value, str):
        return False
    try:
        when = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return when > now
