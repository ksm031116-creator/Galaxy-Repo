"""worker 시작 전 점검. API 키가 있으면 AI 줄을 켜지 않는다(설계 §6.1, PRD AI01)."""
from enum import Enum

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.bootstrap.settings import Settings


class AiLaneState(Enum):
    READY = "ready"
    WAITING_FOR_TOKEN = "waiting_for_token"


class ForbiddenAiCredentials(RuntimeError):
    """구독 대신 API 키가 쓰이지 않도록, 있으면 켜지 않는다. 값은 메시지에 넣지 않는다."""


def ai_lane_state(settings: "Settings") -> AiLaneState:
    if settings.forbidden_ai_env:
        names = ", ".join(settings.forbidden_ai_env)
        raise ForbiddenAiCredentials(
            f"{names} is set in the worker environment; refusing to run the AI lane "
            "(the service must use the Claude subscription login only)"
        )
    return AiLaneState.READY if settings.claude_token_present else AiLaneState.WAITING_FOR_TOKEN
