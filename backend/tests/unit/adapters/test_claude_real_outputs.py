"""실제 Claude 출력(2026-12-01 캡처, CLI 2.1.229, 모델 claude-sonnet-5)을 어댑터에 그대로 먹인다.

`s1_*.json`의 `envelope`(= `claude -p --output-format json`이 찍은 JSON)과 `_probe`의 종료 코드·stderr를
운영과 같은 길(ClaudeCliRunner.run)로 읽는다. 실제 Claude는 부르지 않는다.

사용량 규칙(PRD "토큰은 AI에 보낸 글과 받은 글을 합친 수"): 센 토큰 = 보낸 쪽(input_tokens + cache_creation_input_tokens
+ cache_read_input_tokens) + 받은 쪽(output_tokens). 캐시 토큰도 모델이 읽은 글이므로 보낸 쪽에 한 번씩 더한다.
`modelUsage`의 같은 숫자는 읽지 않아 이중으로 세지 않는다.
"""
import json
from pathlib import Path

import pytest

from app.application.ports.ai_runner import AiBadOutput, AiLoginFailed, AiQuotaExceeded, AiTransientError
from tests.unit.adapters.test_claude_cli_runner import FakeCommands, request, runner

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "claude"
FAKE_TOKEN = "sk-ant-oat01-NOT-IN-THE-FILES-0123456789"


def load(name):
    data = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    probe = data["_probe"]
    return FakeCommands(json.dumps(data["envelope"]), stderr=probe["stderr"], returncode=probe["returncode"])


def test_no_real_token_is_stored_in_the_fixtures():
    for path in FIXTURES.glob("s1_*.json"):
        assert "sk-ant" not in path.read_text(encoding="utf-8")


def test_schema_tools_off_reads_structured_output_and_counts_660_plus_124():
    res = runner(load("s1_schema_tools_off.json")).run(request())
    assert res.data == {"ok": True, "word": res.data["word"]} and res.data["ok"] is True
    assert (res.usage.input_tokens, res.usage.output_tokens) == (660, 124)
    assert res.usage.counted_tokens == 784 and res.usage.estimated is False
    assert res.model == "claude-sonnet-5"


def test_schema_tools_default_counts_cache_creation_tokens_once():
    res = runner(load("s1_schema_tools_default.json")).run(request())
    assert res.data["ok"] is True
    # input 2 + cache_creation 21648 + cache_read 0 = 21650 보낸 쪽, output 74
    assert (res.usage.input_tokens, res.usage.output_tokens) == (21650, 74)
    assert res.usage.counted_tokens == 21724


def test_text_json_tools_off_parses_plain_json_without_a_code_fence():
    res = runner(load("s1_text_json_tools_off.json"), mode="text_json").run(request("answer"))
    assert res.data["ok"] is True and "word" in res.data
    assert res.usage.counted_tokens == 257 + 17


def test_text_json_tools_default_counts_cache_creation_tokens():
    res = runner(load("s1_text_json_tools_default.json"), mode="text_json").run(request("answer"))
    assert res.data["ok"] is True
    assert res.usage.counted_tokens == 2 + 21599 + 17


def test_schema_mode_stderr_noise_on_success_is_ignored():
    fake = load("s1_schema_tools_off.json")
    assert "configuration file not found" in fake.result.stderr.decode()
    assert runner(fake).run(request()).data["ok"] is True


def test_invalid_token_output_is_a_login_failure_not_quota_nor_transient():
    fake = load("s1_login_error_invalid_token.json")
    assert fake.result.returncode == 1
    with pytest.raises(AiLoginFailed) as e:
        runner(fake).run(request())
    err = e.value
    assert not isinstance(err, (AiQuotaExceeded, AiTransientError, AiBadOutput))
    assert err.counts_as_attempt is False
    assert "401" in str(err) and "sk-ant" not in str(err) and "oat01" not in str(err)
    assert err.usage is not None and err.usage.counted_tokens == 0


def test_login_error_text_with_a_token_inside_is_redacted_in_the_stored_error():
    data = json.loads((FIXTURES / "s1_login_error_invalid_token.json").read_text(encoding="utf-8"))
    data["envelope"]["result"] += f" ({FAKE_TOKEN})"
    fake = FakeCommands(json.dumps(data["envelope"]), returncode=1)
    with pytest.raises(AiLoginFailed) as e:
        runner(fake).run(request())
    assert FAKE_TOKEN not in str(e.value) and "[REDACTED]" in str(e.value)
