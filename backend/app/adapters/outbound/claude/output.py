"""`claude -p --output-format json` 결과 읽기와 실패 분류 (설계 §6.3, §6.4).

2026-12-01 실제 출력(CLI 2.1.229, 모델 claude-sonnet-5)으로 확인했다: 성공은 `structured_output`(schema)이나
`result` 글자(text_json, 울타리 없는 JSON), 사용량은 `usage`. 잘못된 토큰은 종료 코드 1, `is_error: true`,
`subtype`은 "success" 그대로, `result`는 "Failed to authenticate. API Error: 401 ..."이다
(tests/unit/adapters/test_claude_real_outputs.py). 한도·과부하 문구는 아직 실제로 보지 못한 가정이다.
칸이 빠져도 죽지 않게 읽는다. 저장본은 tests/fixtures/claude/README.md.

**토큰 세는 규칙** (PRD "토큰은 AI에 보낸 글과 받은 글을 합친 수"): 센 토큰 = 보낸 쪽 + 받은 쪽.
보낸 쪽 = input_tokens + cache_creation_input_tokens + cache_read_input_tokens, 받은 쪽 = output_tokens.
캐시로 읽거나 만든 토큰도 모델에 들어간 글이므로 보낸 쪽에 한 번씩만 더한다(`modelUsage`는 같은 숫자라 읽지 않는다).
도구를 끄면(`--tools ""`) 캐시가 거의 없고, 켜 두면 호출마다 약 2만 1천 토큰이 더 붙는다.
"""
from __future__ import annotations

import json
import math
import re
from collections.abc import Iterable
from datetime import UTC, datetime

from app.application.ports.ai_runner import (
    AiBadOutput,
    AiCallError,
    AiLoginFailed,
    AiQuotaExceeded,
    AiTransientError,
    AiUsage,
)

MAX_ERROR_LEN = 2000
REDACTED = "[REDACTED]"
_TOKEN_PATTERN = re.compile(r"sk-ant-[A-Za-z0-9_\-]+")
_RESET_EPOCH = re.compile(r"limit reached\|(\d{9,})", re.IGNORECASE)

QUOTA_MARKERS = ("usage limit", "limit reached", "hit your limit", "out of extra usage", "quota")
LOGIN_MARKERS = (
    "invalid api key", "/login", "not logged in", "oauth token", "token has expired", "authentication",
    "unauthorized", "401", "invalid bearer", "credentials",
)
TRANSIENT_MARKERS = (
    "overloaded", "529", "500 ", "502", "503", "504", "econnreset", "econnrefused", "etimedout", "enotfound",
    "eai_again", "fetch failed", "socket hang up", "network", "connection error", "rate limit", "rate_limit", "429",
)


def redact(text: str, secrets: Iterable[str | None] = ()) -> str:
    """토큰 글자를 가리고 길이를 줄인다. 저장(last_error)과 기록 전에 쓴다."""
    out = text or ""
    for secret in secrets:
        if secret and len(secret) >= 8:
            out = out.replace(secret, REDACTED)
    out = _TOKEN_PATTERN.sub(REDACTED, out)
    return out[:MAX_ERROR_LEN]


def parse_envelope(stdout: str) -> dict | None:
    """마지막 JSON 객체 한 덩어리를 읽는다. 아니면 None."""
    text = (stdout or "").strip()
    if not text:
        return None
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        last = text.splitlines()[-1].strip()
        try:
            value = json.loads(last)
        except json.JSONDecodeError:
            return None
    return value if isinstance(value, dict) else None


def json_from_text(text: object) -> object | None:
    """모델이 쓴 글에서 JSON 값을 꺼낸다(```json 울타리, 앞뒤 설명 허용)."""
    if not isinstance(text, str) or not text.strip():
        return None
    body = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", body, re.DOTALL)
    if fence:
        body = fence.group(1).strip()
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        pass
    start, end = body.find("{"), body.rfind("}")
    if 0 <= start < end:
        try:
            return json.loads(body[start : end + 1])
        except json.JSONDecodeError:
            return None
    return None


def _int(value: object) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else 0


def read_usage(envelope: dict | None, sent_chars: int, received_chars: int) -> AiUsage:
    """사용량 칸을 읽는다. 없으면 글자 수로 어림하고 estimated를 켠다(2글자 = 1토큰으로 어림)."""
    usage = envelope.get("usage") if envelope else None
    if isinstance(usage, dict) and ("input_tokens" in usage or "output_tokens" in usage):
        inp = (_int(usage.get("input_tokens")) + _int(usage.get("cache_creation_input_tokens"))
               + _int(usage.get("cache_read_input_tokens")))
        return AiUsage(inp, _int(usage.get("output_tokens")), False)
    return AiUsage(max(1, math.ceil(sent_chars / 2)), max(1, math.ceil(received_chars / 2)), True)


def read_model(envelope: dict | None, fallback: str | None) -> str | None:
    models = envelope.get("modelUsage") if envelope else None
    if isinstance(models, dict) and models:
        return next(iter(models))
    model = envelope.get("model") if envelope else None
    return model if isinstance(model, str) and model else fallback


def is_error(envelope: dict | None, returncode: int | None) -> bool:
    if envelope is None:
        return True
    if envelope.get("is_error") is True:
        return True
    subtype = envelope.get("subtype")
    if isinstance(subtype, str) and subtype.startswith("error"):
        return True
    return returncode not in (0, None) and "structured_output" not in envelope and "result" not in envelope


def error_text(envelope: dict | None, stdout: str, stderr: str) -> str:
    parts = []
    if envelope:
        for key in ("result", "error", "message", "subtype"):
            value = envelope.get(key)
            if isinstance(value, str) and value:
                parts.append(value)
            elif isinstance(value, dict):
                parts.append(json.dumps(value, ensure_ascii=False))
    else:
        parts.append(stdout or "")
    parts.append(stderr or "")
    return " | ".join(p.strip() for p in parts if p and p.strip())


def classify_failure(text: str, now: datetime, secrets: Iterable[str | None], usage: AiUsage | None) -> AiCallError:
    """오류 글을 §6.4의 종류로 나눈다. 순서: 한도 -> 로그인 -> 연결·과부하 -> 나머지(읽을 답 없음)."""
    safe = redact(text, secrets)
    low = text.lower()
    if any(m in low for m in QUOTA_MARKERS):
        retry_at = None
        m = _RESET_EPOCH.search(text)
        if m:
            at = datetime.fromtimestamp(int(m.group(1)), UTC)
            retry_at = at if at > now else None
        return AiQuotaExceeded(safe, retry_at=retry_at, usage=usage)
    if any(m in low for m in LOGIN_MARKERS):
        return AiLoginFailed(safe, usage=usage)
    if any(m in low for m in TRANSIENT_MARKERS):
        return AiTransientError(safe, usage=usage)
    return AiBadOutput(safe or "no output", usage=usage)
