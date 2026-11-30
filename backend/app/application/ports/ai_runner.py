"""Claude 호출 포트 (설계 §3.3 AiAnalyst의 아래 겹, §6). 대화 없이 한 번 부르고 끝난다.

실패는 §6.4의 분류대로 예외 종류로 알린다. `counts_as_attempt`가 False인 실패(한도, 연결, 로그인,
토큰 없음)는 작업 시도 횟수에 세지 않는다. 메시지에는 토큰 글자가 들어 있지 않다(어댑터가 가린다).
"""
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

ANALYZE = "analyze"
ANSWER = "answer"
CATEGORY_REVIEW = "category_review"


@dataclass(frozen=True)
class AiCallRequest:
    purpose: str  # analyze | answer | category_review (시간 제한을 정한다)
    system_prompt: str
    input_text: str  # 표준 입력으로만 들어간다
    schema: Mapping  # 답의 JSON 틀


@dataclass(frozen=True)
class AiUsage:
    input_tokens: int
    output_tokens: int
    estimated: bool

    @property
    def counted_tokens(self) -> int:
        return self.input_tokens + self.output_tokens


@dataclass(frozen=True)
class AiCallResult:
    data: object  # 틀 검사 전의 답(JSON 값)
    usage: AiUsage
    model: str | None
    duration_ms: int


class AiCallError(Exception):
    code = "ai.failed"
    counts_as_attempt = True

    def __init__(self, message: str = "", usage: AiUsage | None = None, model: str | None = None) -> None:
        super().__init__(f"{self.code}: {message}" if message else self.code)
        self.usage = usage
        self.model = model


class AiNoToken(AiCallError):
    code = "ai.no_token"
    counts_as_attempt = False


class AiQuotaExceeded(AiCallError):
    code = "ai.quota"
    counts_as_attempt = False

    def __init__(self, message: str = "", retry_at: datetime | None = None, **kw) -> None:
        super().__init__(message, **kw)
        self.retry_at = retry_at


class AiTransientError(AiCallError):
    code = "ai.connection"
    counts_as_attempt = False


class AiLoginFailed(AiCallError):
    code = "ai.login_failed"
    counts_as_attempt = False


class AiTimeout(AiCallError):
    code = "ai.timeout"


class AiBadOutput(AiCallError):
    code = "ai.bad_output"


class AiRunner(Protocol):
    def run(self, request: AiCallRequest) -> AiCallResult: ...
