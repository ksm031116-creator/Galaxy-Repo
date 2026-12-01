"""FR114 가져온 이력: 표시(change_marks)가 있으면 Commit 의 at 을 원래 시각으로 보여 준다 (순수)."""
from datetime import datetime, timedelta, timezone

from app.domain.commits import build_commits
from tests.unit.domain.test_commits import CREATED, doc, entry, snap, ver

ORIGINAL = datetime(2026, 8, 15, 10, 10, 0, tzinfo=timezone.utc)


def test_commits_without_marks_have_null_note_and_recorded_at():
    versions, audit = [ver(1, snap(), 5)], [CREATED, entry("document.updated", 5)]
    for commits in (build_commits(doc(), versions, audit), build_commits(doc(), versions, audit, {})):
        assert all(c["note"] is None and c["recorded_at"] is None for c in commits)


def test_mark_on_the_first_change_uses_version_no_zero():
    marks = {0: {"authored_at": ORIGINAL, "note": "lab/x_ORIG.py"}}
    first = build_commits(doc(), [], [CREATED], marks)[0]
    assert first["at"] == "2026-08-15T10:10:00Z" and first["recorded_at"] == "2026-12-01T01:00:00Z"
    assert first["note"] == "lab/x_ORIG.py"


def test_mark_on_a_revision_is_found_by_the_version_row_it_created():
    versions = [ver(4, snap(), 5)]
    marks = {4: {"authored_at": ORIGINAL, "note": "x_0815_fix.py"}}
    commits = build_commits(doc(), versions, [CREATED, entry("document.revision_uploaded", 5)], marks)
    assert commits[0]["at"] == "2026-12-01T01:00:00Z" and commits[0]["note"] is None
    assert commits[1]["at"] == "2026-08-15T10:10:00Z" and commits[1]["recorded_at"] == "2026-12-01T01:05:00Z"
    assert commits[1]["note"] == "x_0815_fix.py"
    assert commits[1]["action"] == "revision_uploaded"  # 종류는 실제 시각의 변경 로그와 맞춘다


def test_note_only_mark_keeps_the_real_time_and_has_no_recorded_at():
    commits = build_commits(doc(), [], [CREATED], {0: {"authored_at": None, "note": "메모만"}})
    assert commits[0]["at"] == "2026-12-01T01:00:00Z" and commits[0]["recorded_at"] is None
    assert commits[0]["note"] == "메모만"


def test_commit_ids_do_not_depend_on_marks():
    versions = [ver(1, snap(), 5)]
    audit = [CREATED, entry("document.revision_uploaded", 5)]
    plain = [c["id"] for c in build_commits(doc(), versions, audit)]
    marked = build_commits(doc(), versions, audit, {0: {"authored_at": ORIGINAL, "note": "a"},
                                                    1: {"authored_at": ORIGINAL, "note": "b"}})
    assert [c["id"] for c in marked] == plain and [c["seq"] for c in marked] == [1, 2]


def test_seq_follows_insertion_order_even_when_original_times_go_backwards():
    versions = [ver(1, snap(), 5), ver(2, snap(title="x"), 6)]
    marks = {0: {"authored_at": ORIGINAL + timedelta(days=2), "note": None},
             1: {"authored_at": ORIGINAL, "note": None}}
    commits = build_commits(doc(), versions, [CREATED], marks)
    assert [c["seq"] for c in commits] == [1, 2, 3] and commits[0]["at"] > commits[1]["at"]
    assert commits[2]["at"] == "2026-12-01T01:06:00Z" and commits[2]["recorded_at"] is None


def test_action_matching_still_uses_the_real_time_of_the_audit_entry():
    # 표시의 시각이 변경 로그의 시각과 전혀 달라도 종류는 실제 시각으로 맞춘다
    versions = [ver(1, snap(), 5), ver(2, snap(title="x"), 6, kind="ai")]
    audit = [CREATED, entry("document.revision_uploaded", 5), entry("document.analyzed", 6)]
    marks = {1: {"authored_at": ORIGINAL, "note": None}}
    assert [c["action"] for c in build_commits(doc(), versions, audit, marks)] == [
        "created", "revision_uploaded", "analyzed"]
