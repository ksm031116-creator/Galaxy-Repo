"""Claude CLI 어댑터: 명령 모양, 환경, 빈 폴더, 시간 제한, 결과 읽기, 실패 분류, 토큰 가리기 (설계 §6, §12.3).

실제 Claude는 부르지 않는다. 가짜 ProcessRunner가 저장해 둔(가정) 출력을 돌려준다.
"""
import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.adapters.outbound.claude.cli_runner import ClaudeCliRunner, ClaudeOptions
from app.application.ports.ai_runner import (
    AiBadOutput,
    AiCallRequest,
    AiLoginFailed,
    AiNoToken,
    AiQuotaExceeded,
    AiTimeout,
    AiTransientError,
)
from app.application.ports.ingest import ProcessResult

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "claude"
TOKEN = "sk-ant-oat01-SECRET-TOKEN-VALUE-1234567890"
NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)
SCHEMA = {"type": "object", "properties": {"title": {"type": "string"}}, "required": ["title"]}
ENV = {
    "PATH": "/usr/local/bin:/usr/bin:/bin",
    "HOME": "/home/app",
    "CLAUDE_CODE_OAUTH_TOKEN": TOKEN,
    "ANTHROPIC_API_KEY": "should-never-pass",
    "ANTHROPIC_AUTH_TOKEN": "should-never-pass",
    "POSTGRES_PASSWORD": "db-secret",
    "DATABASE_URL": "postgresql://x:db-secret@db/x",
}


def fixture(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


class FakeCommands:
    def __init__(self, stdout="", stderr="", returncode=0, timed_out=False):
        self.result = ProcessResult(-9 if returncode is None else returncode, stdout.encode(), stderr.encode(),
                                    timed_out)
        self.calls = []

    def run(self, argv, *, timeout, memory_limit_bytes=None, env=None, cwd=None, stdin=None):
        self.calls.append({
            "argv": list(argv), "stdin": stdin.decode("utf-8"), "env": dict(env), "cwd": cwd,
            "cwd_entries": os.listdir(cwd), "cwd_existed": os.path.isdir(cwd), "timeout": timeout,
            "memory_limit": memory_limit_bytes,
        })
        return self.result


def runner(commands, mode="schema", env=ENV, model="sonnet"):
    return ClaudeCliRunner(commands, env, lambda: ClaudeOptions(model=model, output_mode=mode), clock=lambda: NOW)


def request(purpose="analyze", text="자료 내용"):
    return AiCallRequest(purpose=purpose, system_prompt="고정 지시문", input_text=text, schema=SCHEMA)


# --- 명령 모양 ---

def test_schema_mode_builds_exact_command_with_no_positional_arguments():
    fake = FakeCommands(fixture("assumed_schema_success.json"))
    runner(fake).run(request())
    argv = fake.calls[0]["argv"]
    assert argv == [
        "claude", "-p", "--output-format", "json",
        "--json-schema", json.dumps(SCHEMA, ensure_ascii=False),
        "--tools", "",
        "--system-prompt", "고정 지시문",
        "--model", "sonnet", "--effort", "low", "--safe-mode", "--no-session-persistence",
        "--disable-slash-commands", "--strict-mcp-config",
    ]
    assert "--bare" not in argv
    assert "--dangerously-skip-permissions" not in argv
    assert fake.calls[0]["stdin"] == "자료 내용"
    assert "자료 내용" not in " ".join(argv)


def test_every_value_follows_its_flag_so_nothing_is_positional():
    fake = FakeCommands(fixture("assumed_schema_success.json"))
    runner(fake).run(request())
    argv = fake.calls[0]["argv"][1:]
    takes_value = {"--output-format", "--json-schema", "--tools", "--system-prompt", "--model", "--effort"}
    i = 0
    while i < len(argv):
        assert argv[i].startswith("-"), f"positional argument: {argv[i]!r}"
        i += 2 if argv[i] in takes_value else 1


def test_text_json_mode_drops_json_schema_and_puts_schema_in_the_system_prompt():
    fake = FakeCommands(fixture("assumed_text_json_success.json"))
    runner(fake, mode="text_json").run(request(purpose="answer"))
    argv = fake.calls[0]["argv"]
    assert "--json-schema" not in argv
    prompt = argv[argv.index("--system-prompt") + 1]
    assert prompt.startswith("고정 지시문") and json.dumps(SCHEMA, ensure_ascii=False) in prompt
    assert argv[argv.index("--tools") + 1] == ""


def test_model_comes_from_settings():
    fake = FakeCommands(fixture("assumed_schema_success.json"))
    runner(fake, model="haiku").run(request())
    argv = fake.calls[0]["argv"]
    assert argv[argv.index("--model") + 1] == "haiku"


# --- 실행 환경 ---

def test_environment_is_allow_listed_and_has_no_api_keys():
    fake = FakeCommands(fixture("assumed_schema_success.json"))
    runner(fake).run(request())
    env = fake.calls[0]["env"]
    assert set(env) == {"PATH", "HOME", "CLAUDE_CODE_OAUTH_TOKEN", "DISABLE_AUTOUPDATER"}
    assert env["DISABLE_AUTOUPDATER"] == "1" and env["CLAUDE_CODE_OAUTH_TOKEN"] == TOKEN
    assert "ANTHROPIC_API_KEY" not in env and "ANTHROPIC_AUTH_TOKEN" not in env
    assert "db-secret" not in json.dumps(env)


def test_runs_in_a_fresh_empty_directory_that_is_removed_afterwards():
    fake = FakeCommands(fixture("assumed_schema_success.json"))
    r = runner(fake)
    r.run(request())
    r.run(request())
    first, second = fake.calls
    assert first["cwd_existed"] and first["cwd_entries"] == []
    assert first["cwd"] != second["cwd"]
    assert not os.path.exists(first["cwd"])


@pytest.mark.parametrize("purpose,seconds", [("analyze", 120), ("category_review", 120), ("answer", 45)])
def test_time_limit_depends_on_purpose(purpose, seconds):
    fake = FakeCommands(fixture("assumed_schema_success.json"))
    runner(fake).run(request(purpose=purpose))
    assert fake.calls[0]["timeout"] == seconds


def test_unknown_purpose_is_a_programming_error():
    with pytest.raises(ValueError):
        runner(FakeCommands("{}")).run(request(purpose="chat"))


def test_no_token_does_not_run_anything():
    fake = FakeCommands(fixture("assumed_schema_success.json"))
    env = {k: v for k, v in ENV.items() if k != "CLAUDE_CODE_OAUTH_TOKEN"}
    with pytest.raises(AiNoToken) as e:
        runner(fake, env=env).run(request())
    assert fake.calls == [] and e.value.counts_as_attempt is False


# --- 결과 읽기와 사용량 ---

def test_schema_mode_reads_structured_output_and_usage():
    res = runner(FakeCommands(fixture("assumed_schema_success.json"))).run(request())
    assert res.data["title"] == "브랜드 리뉴얼 사례 모음"
    assert res.usage.input_tokens == 1500 and res.usage.output_tokens == 210
    assert res.usage.counted_tokens == 1710 and res.usage.estimated is False
    assert res.model == "claude-sonnet-assumed" and res.duration_ms == 8123


def test_text_json_mode_reads_json_inside_code_fence():
    res = runner(FakeCommands(fixture("assumed_text_json_success.json")), mode="text_json").run(request("answer"))
    assert res.data["found"] is True and res.data["citations"][0]["chunk_id"] == 7
    assert res.model == "sonnet"  # 모델 사용량 칸이 없으면 설정값


def test_missing_usage_is_estimated_from_lengths():
    res = runner(FakeCommands(fixture("assumed_no_usage.json"))).run(request(text="가" * 400))
    assert res.usage.estimated is True and res.usage.input_tokens > 0 and res.usage.output_tokens > 0


def test_schema_mode_without_structured_output_and_no_json_text_is_bad_output():
    with pytest.raises(AiBadOutput) as e:
        runner(FakeCommands(fixture("assumed_schema_missing_structured_output.json"))).run(request())
    assert e.value.counts_as_attempt is True
    assert e.value.usage is not None and e.value.usage.input_tokens == 700


def test_schema_mode_falls_back_to_json_in_result_text():
    body = json.dumps({"type": "result", "is_error": False, "result": '{"title": "x"}'})
    assert runner(FakeCommands(body)).run(request()).data == {"title": "x"}


def test_non_json_stdout_is_bad_output_and_stored_text_is_redacted():
    out = fixture("assumed_broken_output.txt") + f" token={TOKEN}"
    with pytest.raises(AiBadOutput) as e:
        runner(FakeCommands(out, returncode=1)).run(request())
    assert TOKEN not in str(e.value) and "[REDACTED]" in str(e.value)


def test_empty_stdout_is_bad_output():
    with pytest.raises(AiBadOutput):
        runner(FakeCommands("", returncode=0)).run(request())


# --- 실패 분류 (§6.4) ---

def test_quota_with_reset_time():
    with pytest.raises(AiQuotaExceeded) as e:
        runner(FakeCommands(fixture("assumed_quota_error.json"), returncode=1)).run(request())
    assert e.value.counts_as_attempt is False
    assert e.value.retry_at == datetime.fromtimestamp(1796090400, UTC)


def test_quota_without_reset_time_leaves_it_to_the_caller():
    with pytest.raises(AiQuotaExceeded) as e:
        runner(FakeCommands(fixture("assumed_quota_error_no_time.json"), returncode=1)).run(request())
    assert e.value.retry_at is None


def test_quota_reset_time_in_the_past_is_ignored():
    body = json.dumps({"is_error": True, "result": "Claude AI usage limit reached|1000"})
    with pytest.raises(AiQuotaExceeded) as e:
        runner(FakeCommands(body)).run(request())
    assert e.value.retry_at is None


def test_overload_is_transient_and_not_counted():
    with pytest.raises(AiTransientError) as e:
        runner(FakeCommands(fixture("assumed_overloaded_error.json"), returncode=1)).run(request())
    assert e.value.counts_as_attempt is False


@pytest.mark.parametrize("stderr", ["Error: connect ECONNREFUSED 1.2.3.4:443", "fetch failed", "socket hang up"])
def test_connection_errors_in_stderr_are_transient(stderr):
    with pytest.raises(AiTransientError):
        runner(FakeCommands("", stderr=stderr, returncode=1)).run(request())


def test_login_failure_is_not_counted_and_redacted():
    body = json.dumps({"is_error": True, "result": f"OAuth token has expired: {TOKEN}"})
    with pytest.raises(AiLoginFailed) as e:
        runner(FakeCommands(body, returncode=1)).run(request())
    assert e.value.counts_as_attempt is False and TOKEN not in str(e.value)
    with pytest.raises(AiLoginFailed):
        runner(FakeCommands(fixture("assumed_login_error.json"), returncode=1)).run(request())


def test_timeout_is_counted():
    with pytest.raises(AiTimeout) as e:
        runner(FakeCommands("", returncode=None, timed_out=True)).run(request())
    assert e.value.counts_as_attempt is True


def test_other_errors_are_bad_output():
    body = json.dumps({"is_error": True, "subtype": "error_during_execution", "result": "something odd"})
    with pytest.raises(AiBadOutput):
        runner(FakeCommands(body, returncode=1)).run(request())


def test_long_error_text_is_cut():
    body = json.dumps({"is_error": True, "result": "x" * 10000})
    with pytest.raises(AiBadOutput) as e:
        runner(FakeCommands(body, returncode=1)).run(request())
    assert len(str(e.value)) < 2100


def test_clock_is_used_for_nothing_but_reset_checks():
    # 한도 시각이 지금보다 뒤면 그대로 쓴다
    later = int((NOW + timedelta(hours=2)).timestamp())
    body = json.dumps({"is_error": True, "result": f"Claude AI usage limit reached|{later}"})
    with pytest.raises(AiQuotaExceeded) as e:
        runner(FakeCommands(body)).run(request())
    assert e.value.retry_at == NOW + timedelta(hours=2)
