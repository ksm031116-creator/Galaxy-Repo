"""가져온 이력(FR114): 올리기 폼 항목 `authored_at`, `note`, `analyze` 를 다듬고 거른다 (순수).

- `authored_at`: ISO 8601, 시간대 필수. 지금 + 5분보다 뒤면 거절한다. UTC 로 바꿔 돌려준다.
- `note`: 제어 문자를 빼고 앞뒤 공백을 자른 뒤 200자까지.
- `analyze`: "false"(대소문자 무관)면 AI 정리를 건너뛴다. 생략·"true"는 정리한다. 다른 값은 거절한다.
- 빈 값은 주지 않은 것으로 본다. 셋 다 안 줬으면 None.
"""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

MAX_NOTE_CHARS = 200
FUTURE_SLACK = timedelta(minutes=5)


class InvalidImportMark(ValueError):
    def __init__(self, field: str) -> None:
        super().__init__(field)
        self.field = field


@dataclass(frozen=True)
class ImportMark:
    authored_at: datetime | None
    note: str | None
    analyze: bool

    @property
    def has_mark(self) -> bool:
        """`change_marks` 행으로 남길 것(원래 시각이나 메모)이 있는가."""
        return self.authored_at is not None or self.note is not None


def _clean_note(raw: str | None) -> str | None:
    if raw is None:
        return None
    text = "".join(ch for ch in raw if unicodedata.category(ch) != "Cc").strip()
    if len(text) > MAX_NOTE_CHARS:
        raise InvalidImportMark("note")
    return text or None


def _parse_time(raw: str | None, now: datetime) -> datetime | None:
    if raw is None or not raw.strip():
        return None
    try:
        value = datetime.fromisoformat(raw.strip())
    except ValueError:
        raise InvalidImportMark("authored_at") from None
    if value.tzinfo is None or value.utcoffset() is None:
        raise InvalidImportMark("authored_at")
    value = value.astimezone(timezone.utc)
    if value > now.astimezone(timezone.utc) + FUTURE_SLACK:
        raise InvalidImportMark("authored_at")
    return value


def _parse_analyze(raw: str | None) -> bool | None:
    if raw is None or not raw.strip():
        return None
    value = raw.strip().lower()
    if value not in ("true", "false"):
        raise InvalidImportMark("analyze")
    return value == "true"


def parse_import_mark(authored_at: str | None, note: str | None, analyze: str | None,
                      now: datetime) -> ImportMark | None:
    when, text, flag = _parse_time(authored_at, now), _clean_note(note), _parse_analyze(analyze)
    if when is None and text is None and flag is None:
        return None
    return ImportMark(when, text, True if flag is None else flag)
