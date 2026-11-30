"""worker 조립: AI 줄이 막혔을 때와 토큰이 없을 때."""
import pytest

from app.adapters.inbound.worker.main import build_worker
from app.adapters.inbound.worker.preflight import ForbiddenAiCredentials
from app.bootstrap.settings import load_settings


def test_worker_has_two_lanes_and_scheduler_with_empty_registry():
    w = build_worker(load_settings({"CLAUDE_CODE_OAUTH_TOKEN": "t"}), container=None)
    assert [l.lane for l in w.lanes] == ["ingest", "ai"]
    assert w.ai_enabled is True
    assert w.registry.is_empty()


def test_missing_token_keeps_worker_alive_with_ai_waiting():
    w = build_worker(load_settings({}), container=None)
    assert w.ai_enabled is False
    assert [l.lane for l in w.lanes] == ["ingest", "ai"]


def test_api_key_present_refuses_to_build_the_worker():
    with pytest.raises(ForbiddenAiCredentials):
        build_worker(load_settings({"ANTHROPIC_API_KEY": "sk-x"}), container=None)
