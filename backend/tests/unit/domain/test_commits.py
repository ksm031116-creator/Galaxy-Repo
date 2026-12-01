"""Yggdrasil Diff 커밋 목록 규칙 (순수)."""
from datetime import datetime, timedelta, timezone

from app.domain.commits import build_commits, diff_texts

T0 = datetime(2026, 12, 1, 1, 0, 0, tzinfo=timezone.utc)


def at(n):
    return T0 + timedelta(minutes=n)


def doc(**kw):
    base = dict(id=7, kind="file", title="현재 제목", summary="s", keywords=["k"], category_id=2, markdown="a\nb\nc\n",
                content_hash="h1", original_name="a.py", mime="text/x-python", size_bytes=6, created_at=at(0),
                uploader={"id": 1, "login_id": "owner"})
    base.update(kw)
    return base


def snap(**kw):
    base = dict(title="t", summary="s", keywords=["k"], category_id=2, body_markdown="a\nb\n")
    base.update(kw)
    return base


def ver(no, snapshot, minute, kind="user", login="owner", change_set_id=None):
    return dict(version_no=no, snapshot=snapshot, changed_by_kind=kind, changed_by_login=login,
                created_at=at(minute), change_set_id=change_set_id)


def entry(action, minute, doc_id=7, **kw):
    return dict(at=at(minute), action=action, target_id=doc_id, actor_kind="user", actor_login_id="owner", detail=kw or None)


CREATED = entry("document.created", 0)


def test_document_without_versions_has_one_head_commit():
    commits = build_commits(doc(), [], [CREATED])
    assert len(commits) == 1
    c = commits[0]
    assert (c["seq"], c["version_no"], c["is_head"], c["action"]) == (1, None, True, "created")
    assert c["actor"] == {"kind": "user", "login_id": "owner"} and c["at"] == "2026-12-01T01:00:00Z"
    assert c["added_lines"] == 3 and c["removed_lines"] == 0 and c["has_original"] is True
    assert len(c["id"]) == 7 and c["document_title"] == "현재 제목"


def test_edit_makes_a_second_commit_with_changed_fields_and_line_counts():
    versions = [ver(1, snap(title="옛 제목", body_markdown="a\nb\n"), 5)]
    commits = build_commits(doc(), versions, [CREATED, entry("document.updated", 5)])
    first, second = commits
    assert not first["is_head"] and second["is_head"] and second["seq"] == 2
    assert second["version_no"] == 1 and second["action"] == "edited"
    assert second["fields"] == ["title", "body_markdown"]
    assert (second["added_lines"], second["removed_lines"]) == (1, 0)
    assert second["at"] == "2026-12-01T01:05:00Z"


def test_actions_come_from_audit_entries_at_the_same_moment():
    versions = [ver(1, snap(), 1), ver(2, snap(), 2, kind="ai", change_set_id=9), ver(3, snap(), 3),
                ver(4, snap(), 4), ver(5, snap(), 5)]
    audit = [CREATED, entry("document.updated", 1), entry("document.analyzed", 2),
             entry("document.version_restored", 3), entry("change_set.reverted", 4, doc_id=None, documents=[7, 8]),
             entry("document.revision_uploaded", 5)]
    actions = [c["action"] for c in build_commits(doc(), versions, audit)]
    assert actions == ["created", "edited", "analyzed", "restored", "reverted", "revision_uploaded"]


def test_revert_entry_for_other_documents_is_ignored_and_falls_back():
    versions = [ver(1, snap(), 4)]
    audit = [CREATED, entry("change_set.reverted", 4, doc_id=None, documents=[8])]
    assert build_commits(doc(), versions, audit)[1]["action"] == "edited"


def test_fallback_without_audit_uses_ai_or_change_set():
    versions = [ver(1, snap(), 1, kind="ai"), ver(2, snap(), 2, change_set_id=3), ver(3, snap(), 3)]
    assert [c["action"] for c in build_commits(doc(), versions, [])] == ["created", "analyzed", "analyzed", "edited"]


def test_ai_snapshot_without_body_takes_body_from_later_state():
    ai = {k: v for k, v in snap(title="before ai").items() if k != "body_markdown"}
    versions = [ver(1, ai, 2, kind="ai")]
    commits = build_commits(doc(markdown="current body"), versions, [CREATED, entry("document.analyzed", 2)])
    assert commits[0]["state"]["body"] == "current body" == commits[1]["state"]["body"]
    assert commits[1]["fields"] == ["title"] and commits[1]["added_lines"] == 0


def test_revision_commit_records_original_change_and_keeps_old_original_for_earlier_commits():
    old_original = {"content_hash": "h0", "original_name": "old.py", "mime": "text/x-python", "size_bytes": 3}
    versions = [ver(1, snap(original=old_original), 5)]
    commits = build_commits(doc(), versions, [CREATED, entry("document.revision_uploaded", 5)])
    assert commits[0]["state"]["original"]["content_hash"] == "h0"
    assert commits[1]["state"]["original"]["content_hash"] == "h1"
    assert "original" in commits[1]["fields"] and commits[1]["action"] == "revision_uploaded"


def test_memo_has_no_original():
    commits = build_commits(doc(kind="memo", content_hash=None), [], [CREATED])
    assert commits[0]["has_original"] is False


def test_ids_are_deterministic_and_chain_on_parent():
    versions = [ver(1, snap(), 1), ver(2, snap(title="x"), 2)]
    a = build_commits(doc(), versions, [CREATED])
    b = build_commits(doc(), versions, [CREATED])
    assert [c["id"] for c in a] == [c["id"] for c in b]
    assert len({c["id"] for c in a}) == 3 and all(len(c["id"]) == 7 for c in a)
    assert all(set(c["id"]) <= set("0123456789abcdef") for c in a)


def test_same_state_after_different_parent_gets_different_id():
    # 같은 상태가 두 번 나와도(되돌리기) 앞 커밋이 달라 번호가 다르다
    same = snap()
    versions = [ver(1, same, 1), ver(2, snap(title="x"), 2), ver(3, same, 3)]
    ids = [c["id"] for c in build_commits(doc(title="t", markdown="a\nb\n"), versions, [CREATED])]
    assert len(set(ids)) == len(ids) == 4


def test_ids_grow_longer_when_two_commits_collide():
    import app.domain.commits as mod

    # 앞 7글자가 같은 전체 번호 둘을 직접 만들어 규칙만 확인한다
    assert mod._prefix_length(["abcdef0" + "1" * 57, "abcdef0" + "2" * 57]) == 8
    assert mod._prefix_length(["abcdef01" + "1" * 56, "abcdef01" + "2" * 56]) == 9
    assert mod._prefix_length(["a" * 64, "b" * 64]) == 7
    assert mod._prefix_length(["a" * 64]) == 7


def test_commit_without_marker_timestamps_is_stable_for_naive_datetimes():
    naive = datetime(2026, 12, 1, 1, 5, 0)
    versions = [dict(ver(1, snap(), 5), created_at=naive)]
    commits = build_commits(doc(created_at=datetime(2026, 12, 1, 1, 0, 0)), versions, [CREATED])
    assert commits[1]["at"] == "2026-12-01T01:05:00Z" and commits[0]["at"] == "2026-12-01T01:00:00Z"


def test_restore_version_no_is_the_next_commits_version_no_and_null_for_head():
    versions = [ver(1, snap(), 1), ver(2, snap(title="x"), 2)]
    commits = build_commits(doc(), versions, [CREATED])
    assert [c["restore_version_no"] for c in commits] == [1, 2, None]
    assert [c["restore_version_no"] for c in build_commits(doc(), [], [CREATED])] == [None]


def test_document_language_from_the_original_name_at_that_commit():
    old_original = {"content_hash": "h0", "original_name": "old.js", "mime": None, "size_bytes": 3}
    versions = [ver(1, snap(original=old_original), 5)]
    commits = build_commits(doc(), versions, [CREATED, entry("document.revision_uploaded", 5)])
    assert [c["document_language"] for c in commits] == ["javascript", "python"]
    assert build_commits(doc(kind="memo", content_hash=None), [], [CREATED])[0]["document_language"] is None
    assert build_commits(doc(original_name="a.pdf"), [], [CREATED])[0]["document_language"] is None


def test_code_file_counts_code_lines_not_the_fence_lines():
    code1, code2 = "```python\na = 1\nb = 2\n```\n", "```python\na = 1\nb = 3\nc = 4\n```\n"
    versions = [ver(1, snap(body_markdown=code1), 5)]
    first, second = build_commits(doc(markdown=code2), versions, [CREATED, entry("document.updated", 5)])
    assert (first["added_lines"], first["removed_lines"]) == (2, 0)  # 울타리 두 줄은 세지 않는다
    assert (second["added_lines"], second["removed_lines"]) == (2, 1)
    assert diff_texts(None, first) == (None, "a = 1\nb = 2\n")
    assert diff_texts(first, second) == ("a = 1\nb = 2\n", "a = 1\nb = 3\nc = 4\n")


def test_fence_is_kept_when_either_side_is_not_a_single_code_fence():
    code, mixed = "```python\na = 1\n```\n", "```python\na = 1\n```\n덧붙인 글\n"
    first, second = build_commits(doc(markdown=mixed), [ver(1, snap(body_markdown=code), 5)],
                                  [CREATED, entry("document.updated", 5)])
    assert diff_texts(first, second) == (code, mixed)  # 한쪽이 코드 하나가 아니면 본문 그대로 견준다
    assert (second["added_lines"], second["removed_lines"]) == (1, 0)
    # 코드 파일이 아닌 자료는 본문이 울타리 하나여도 그대로 둔다
    plain = build_commits(doc(markdown=code, original_name="a.md"), [], [CREATED])[0]
    assert plain["added_lines"] == 3 and diff_texts(None, plain) == (None, code)
