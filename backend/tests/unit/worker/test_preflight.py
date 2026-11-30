"""worker 시작 전 점검: AI 줄을 켜도 되는지 (설계 §6.1, PRD AI01)."""
import pytest

from app.adapters.inbound.worker.preflight import AiLaneState, ForbiddenAiCredentials, ai_lane_state
from app.bootstrap.settings import load_settings


def test_api_key_in_environment_refuses_the_ai_lane():
    s = load_settings({"ANTHROPIC_API_KEY": "sk-secret", "CLAUDE_CODE_OAUTH_TOKEN": "t"})
    with pytest.raises(ForbiddenAiCredentials) as e:
        ai_lane_state(s)
    assert "ANTHROPIC_API_KEY" in str(e.value)
    assert "sk-secret" not in str(e.value)


def test_auth_token_in_environment_is_also_refused():
    with pytest.raises(ForbiddenAiCredentials):
        ai_lane_state(load_settings({"ANTHROPIC_AUTH_TOKEN": "x"}))


def test_missing_subscription_token_means_waiting_not_crash():
    assert ai_lane_state(load_settings({})) is AiLaneState.WAITING_FOR_TOKEN


def test_token_present_means_ready():
    assert ai_lane_state(load_settings({"CLAUDE_CODE_OAUTH_TOKEN": "t"})) is AiLaneState.READY
