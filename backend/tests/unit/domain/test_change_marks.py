"""FR114 가져온 이력: 올리기 폼 항목(authored_at, note, analyze)을 다듬고 거른다 (순수)."""
from datetime import datetime, timedelta, timezone

import pytest

from app.domain.change_marks import MAX_NOTE_CHARS, InvalidImportMark, parse_import_mark

NOW = datetime(2026, 12, 1, 3, 0, 0, tzinfo=timezone.utc)


def parse(authored_at=None, note=None, analyze=None):
    return parse_import_mark(authored_at, note, analyze, NOW)


def test_nothing_given_means_no_mark_and_blank_values_count_as_not_given():
    assert parse() is None
    assert parse("", "   ", " ") is None
    assert parse(analyze="true") is not None and parse(analyze="true").analyze is True


def test_authored_at_is_parsed_with_its_offset_into_utc():
    mark = parse("2026-08-15T19:10:00+09:00")
    assert mark.authored_at == datetime(2026, 8, 15, 10, 10, 0, tzinfo=timezone.utc)
    assert mark.authored_at.utcoffset() == timedelta(0) and mark.note is None and mark.analyze is True
    assert parse("2026-08-15T10:10:00Z").authored_at == mark.authored_at


@pytest.mark.parametrize("bad", ["yesterday", "2026-13-40T00:00:00Z", "2026-08-15", "2026-08-15T19:10:00", "15/08/2026"])
def test_bad_or_zoneless_authored_at_is_invalid(bad):
    with pytest.raises(InvalidImportMark) as e:
        parse(bad)
    assert e.value.field == "authored_at"


def test_future_limit_is_five_minutes_from_now():
    assert parse((NOW + timedelta(minutes=5)).isoformat()).authored_at == NOW + timedelta(minutes=5)
    with pytest.raises(InvalidImportMark) as e:
        parse((NOW + timedelta(minutes=5, seconds=1)).isoformat())
    assert e.value.field == "authored_at"


def test_note_is_trimmed_and_control_characters_are_removed():
    assert parse(note="  lab/dock\x00_ORIG.py\r\n\t ").note == "lab/dock_ORIG.py"
    assert parse(note="줄\n바꿈").note == "줄바꿈"


def test_note_length_limit_counts_characters_after_cleaning():
    assert parse(note="가" * MAX_NOTE_CHARS).note == "가" * 200
    assert parse(note="가" * 200 + "\x00\n  ").note == "가" * 200
    with pytest.raises(InvalidImportMark) as e:
        parse(note="가" * 201)
    assert e.value.field == "note"


def test_analyze_false_is_case_insensitive_and_other_values_are_invalid():
    assert parse(analyze="false").analyze is False and parse(analyze="False").analyze is False
    assert parse(analyze="false").authored_at is None and parse(analyze="false").note is None
    with pytest.raises(InvalidImportMark) as e:
        parse(analyze="maybe")
    assert e.value.field == "analyze"
