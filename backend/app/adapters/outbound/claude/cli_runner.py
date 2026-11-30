"""Claude Code CLI 어댑터 (설계 §6.1). 구독 로그인 토큰으로 `claude -p`를 한 번 실행한다.

- 명령은 한 가지 모양이고 옵션 뒤에 따로 붙는 글(일반 인자)이 없다. 지시와 자료는 표준 입력으로만 넣는다.
- `--bare`는 쓰지 않는다(구독 로그인을 읽지 않는다).
- 환경은 허용한 것만 새로 만든다: PATH, HOME, CLAUDE_CODE_OAUTH_TOKEN, DISABLE_AUTOUPDATER=1.
- 호출마다 새로 만든 빈 폴더에서 실행하고 끝나면 지운다.
- 시간 제한: analyze·category_review 120초, answer 45초.
- 출력 방식 `ai.output_mode`: schema(기본, --json-schema) | text_json(틀을 지시문에 넣고 글을 JSON으로 읽음).
"""
from __future__ import annotations

import json
import tempfile
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime

from app.adapters.outbound.claude.output import (
    classify_failure,
    error_text,
    is_error,
    json_from_text,
    parse_envelope,
    read_model,
    read_usage,
    redact,
)
from app.application.ports.ai_runner import (
    ANALYZE,
    ANSWER,
    CATEGORY_REVIEW,
    AiBadOutput,
    AiCallRequest,
    AiCallResult,
    AiNoToken,
    AiTimeout,
)
from app.application.ports.ingest import ProcessRunner

TIMEOUT_SECONDS = {ANALYZE: 120, CATEGORY_REVIEW: 120, ANSWER: 45}
TOKEN_ENV = "CLAUDE_CODE_OAUTH_TOKEN"
DEFAULT_PATH = "/usr/local/bin:/usr/bin:/bin"
DEFAULT_HOME = "/home/app"
OUTPUT_MODES = ("schema", "text_json")
TEXT_JSON_INSTRUCTION = (
    "\n\nRespond with exactly one JSON object and nothing else (no prose, no code fence). "
    "It must conform to this JSON Schema:\n"
)


@dataclass(frozen=True)
class ClaudeOptions:
    model: str = "sonnet"
    output_mode: str = "schema"


class ClaudeCliRunner:
    def __init__(
        self,
        processes: ProcessRunner,
        env_source: Mapping[str, str],
        options: Callable[[], ClaudeOptions],
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        executable: str = "claude",
        workdir_parent: str | None = None,
    ) -> None:
        self._processes = processes
        self._env_source = env_source  # os.environ 같은 살아 있는 묶음. 토큰은 부를 때 읽는다
        self._options = options
        self._clock = clock
        self._executable = executable
        self._workdir_parent = workdir_parent

    def build_argv(self, request: AiCallRequest, options: ClaudeOptions) -> list[str]:
        schema = json.dumps(dict(request.schema), ensure_ascii=False)
        argv = [self._executable, "-p", "--output-format", "json"]
        system_prompt = request.system_prompt
        if options.output_mode == "text_json":
            system_prompt += TEXT_JSON_INSTRUCTION + schema
        else:
            argv += ["--json-schema", schema]
        argv += [
            "--tools", "",
            "--system-prompt", system_prompt,
            "--model", options.model,
            "--effort", "low",
            "--safe-mode",
            "--no-session-persistence",
            "--disable-slash-commands",
            "--strict-mcp-config",
        ]
        return argv

    def _env(self, token: str) -> dict[str, str]:
        return {
            "PATH": self._env_source.get("PATH") or DEFAULT_PATH,
            "HOME": self._env_source.get("HOME") or DEFAULT_HOME,
            TOKEN_ENV: token,
            "DISABLE_AUTOUPDATER": "1",
        }

    def run(self, request: AiCallRequest) -> AiCallResult:
        if request.purpose not in TIMEOUT_SECONDS:
            raise ValueError(f"unknown AI purpose: {request.purpose}")
        token = (self._env_source.get(TOKEN_ENV) or "").strip()
        if not token:
            raise AiNoToken("CLAUDE_CODE_OAUTH_TOKEN is not set")
        options = self._options()
        if options.output_mode not in OUTPUT_MODES:
            options = ClaudeOptions(model=options.model, output_mode="schema")
        argv = self.build_argv(request, options)
        with tempfile.TemporaryDirectory(prefix="claude-run-", dir=self._workdir_parent) as workdir:
            started = time.monotonic()
            outcome = self._processes.run(
                argv,
                timeout=TIMEOUT_SECONDS[request.purpose],
                env=self._env(token),
                cwd=workdir,
                stdin=request.input_text.encode("utf-8"),
            )
            elapsed_ms = int((time.monotonic() - started) * 1000)
        secrets = (token,)
        stdout = outcome.stdout.decode("utf-8", "replace")
        stderr = outcome.stderr.decode("utf-8", "replace")
        if outcome.timed_out:
            raise AiTimeout(f"no answer within {TIMEOUT_SECONDS[request.purpose]}s")
        envelope = parse_envelope(stdout)
        sent = len(request.system_prompt) + len(request.input_text)
        usage = read_usage(envelope, sent, len(stdout))
        model = read_model(envelope, options.model)
        if is_error(envelope, outcome.returncode):
            text = error_text(envelope, stdout, stderr)
            raise classify_failure(text, self._clock(), secrets, usage if envelope else None)
        data = envelope.get("structured_output") if options.output_mode == "schema" else None
        if data is None:
            data = json_from_text(envelope.get("result"))
        if data is None:
            raw = envelope.get("result")
            raise AiBadOutput(redact(raw if isinstance(raw, str) else "no readable answer", secrets),
                              usage=usage, model=model)
        duration = envelope.get("duration_ms")
        duration_ms = duration if isinstance(duration, int) and not isinstance(duration, bool) else elapsed_ms
        return AiCallResult(data=data, usage=usage, model=model, duration_ms=duration_ms)
