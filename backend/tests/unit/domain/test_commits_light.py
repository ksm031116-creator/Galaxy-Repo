"""본문 없이 지문만으로 변경 목록 만들기 (Yggdrasil 규모 개선). 순수.

고치기 전 구현(`commits_reference.build_commits`, 본문을 모두 꺼내 계산)과 새 구현(`plan_commits`, 본문 지문만)이
여러 모양의 이력에서 번호(id)·순서·종류·바뀐 항목을 글자까지 같게 내는지, 줄 수 캐시 키로 센 줄 수가 같은지 본다.
"""
import hashlib
import random
from datetime import datetime, timedelta, timezone

import pytest

from app.domain.commits import EMPTY_HASH, apply_line_counts, build_commits, count_lines, plan_commits
from tests.unit.domain import commits_reference as reference

T0 = datetime(2026, 9, 1, 3, 0, 0, tzinfo=timezone.utc)
CODE_A = "```python\nimport os\nprint(os.name)\n```\n"
CODE_B = "```python\nimport os\nprint(os.sep)\nprint('끝')\n```\n"


def at(n):
    return T0 + timedelta(minutes=n)


def h(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def doc(**kw):
    base = dict(id=11, kind="file", title="지금", summary="s", keywords=["k"], category_id=3, markdown=CODE_B,
                content_hash="f2", original_name="x.py", mime="text/x-python", size_bytes=9, created_at=at(0),
                uploader={"id": 1, "login_id": "owner"})
    base.update(kw)
    return base


def ver(no, minute, kind="user", change_set_id=None, **snap):
    return dict(version_no=no, snapshot=snap, changed_by_kind=kind, changed_by_login="owner" if kind == "user" else None,
                created_at=at(minute), change_set_id=change_set_id)


def entry(action, minute, doc_id=11, **detail):
    return dict(at=at(minute), action=action, target_id=doc_id, actor_kind="user", actor_login_id="owner",
                detail=detail or None)


def light(doc_, versions):
    """저장소가 "본문 없이" 돌려주는 모양: 스냅샷에는 body_hash, 자료에는 지금 본문의 지문."""
    def strip(snap):
        out = {k: v for k, v in snap.items() if k != "body_markdown"}
        if isinstance(snap.get("body_markdown"), str):
            out["body_hash"] = h(snap["body_markdown"])
        return out
    d = {k: v for k, v in doc_.items() if k != "markdown"}
    d["body_hash"] = h(doc_["markdown"]) if doc_.get("markdown") is not None else None
    return d, [{**v, "snapshot": strip(v["snapshot"])} for v in versions]


def bodies_of(doc_, versions):
    texts = {h(v["snapshot"]["body_markdown"]): v["snapshot"]["body_markdown"] for v in versions
             if isinstance(v["snapshot"].get("body_markdown"), str)}
    if doc_.get("markdown") is not None:
        texts[h(doc_["markdown"])] = doc_["markdown"]
    texts[EMPTY_HASH] = ""
    return texts


_PUBLIC = ("id", "document_id", "document_title", "seq", "is_head", "at", "recorded_at", "note", "actor", "action",
           "fields", "version_no", "restore_version_no", "document_language", "has_original")


def assert_same(doc_, versions, audit, marks=None):
    ref = reference.build_commits(doc_, versions, audit, marks)
    ldoc, lversions = light(doc_, versions)
    planned = plan_commits(ldoc, lversions, audit, marks)
    assert [[c[k] for k in _PUBLIC] for c in planned] == [[c[k] for k in _PUBLIC] for c in ref]
    texts = bodies_of(doc_, versions)
    counts = {c["line_key"]: count_lines(c["line_key"], texts.get(c["line_key"][0]), texts[c["line_key"][1]])
              for c in planned if c["line_key"] is not None}
    apply_line_counts(planned, counts)
    assert [(c["added_lines"], c["removed_lines"]) for c in planned] == \
           [(c["added_lines"], c["removed_lines"]) for c in ref]
    # 본문을 가진 예전 모양 입력도 그대로 받는다(되돌리기·원본 내려받기 쪽)
    full = build_commits(doc_, versions, audit, marks)
    assert [[c[k] for k in (*_PUBLIC, "added_lines", "removed_lines")] for c in full] == \
           [[c[k] for k in (*_PUBLIC, "added_lines", "removed_lines")] for c in ref]
    assert [c["state"]["body"] for c in full] == [c["state"]["body"] for c in ref]
    return planned


CREATED = entry("document.created", 0)


def test_snapshots_with_bodies_give_the_same_ids():
    versions = [ver(1, 1, title="a", summary="s", keywords=["k"], category_id=3, body_markdown=CODE_A,
                    original={"content_hash": "f1", "original_name": "x.py", "mime": None, "size_bytes": 3})]
    assert_same(doc(), versions, [CREATED, entry("document.revision_uploaded", 1)])


def test_ai_snapshots_without_body_take_the_nearest_later_hash():
    versions = [ver(1, 1, title="a", summary="s", keywords=["k"], category_id=3, body_markdown=CODE_A),
                ver(2, 2, kind="ai", change_set_id=4, title="b", summary="AI", keywords=["k"], category_id=3),
                ver(3, 3, kind="ai", title="c", summary="AI2", keywords=["k", "z"], category_id=5),
                ver(4, 4, title="d", summary="x", keywords=[], category_id=5, body_markdown="평문\r\n둘째 😀")]
    planned = assert_same(doc(), versions, [CREATED, entry("document.analyzed", 2), entry("document.updated", 4)])
    assert planned[1]["state"]["body_hash"] == planned[3]["state"]["body_hash"] == h("평문\r\n둘째 😀")


def test_only_the_original_changes():
    o1 = {"content_hash": "f1", "original_name": "x.py", "mime": None, "size_bytes": 3}
    versions = [ver(1, 1, title="지금", summary="s", keywords=["k"], category_id=3, body_markdown=CODE_B, original=o1)]
    planned = assert_same(doc(), versions, [CREATED, entry("document.revision_uploaded", 1)])
    assert planned[1]["fields"] == ["original"] and planned[1]["line_key"] is None


def test_restore_back_to_an_earlier_state():
    same = dict(title="t", summary="s", keywords=["k"], category_id=3, body_markdown=CODE_A)
    versions = [ver(1, 1, **same), ver(2, 2, **{**same, "title": "u", "body_markdown": CODE_B}), ver(3, 3, **same)]
    planned = assert_same(doc(title="t", markdown=CODE_A), versions,
                          [CREATED, entry("document.updated", 2), entry("document.version_restored", 3)])
    assert len({c["id"] for c in planned}) == 4


def test_imported_history_marks():
    marks = {0: {"authored_at": at(-900), "note": "ORIG"}, 1: {"authored_at": at(-800), "note": "fix"}}
    versions = [ver(1, 1, title="t", summary="s", keywords=["k"], category_id=3, body_markdown=CODE_A)]
    planned = assert_same(doc(), versions, [CREATED, entry("document.revision_uploaded", 1)], marks)
    assert planned[0]["note"] == "ORIG" and planned[1]["recorded_at"] is not None


@pytest.mark.parametrize("markdown", [None, "", "\n"])
def test_missing_or_empty_bodies(markdown):
    versions = [ver(1, 1, title="t", summary="s", keywords=["k"], category_id=3, body_markdown=""),
                ver(2, 2, kind="ai", title="u", summary="s", keywords=["k"], category_id=3)]
    assert_same(doc(markdown=markdown), versions, [CREATED])
    assert_same(doc(markdown=markdown, kind="memo", content_hash=None, original_name=None), [], [CREATED])


def test_language_change_switches_off_unfencing():
    o_md = {"content_hash": "f0", "original_name": "x.md", "mime": None, "size_bytes": 3}
    versions = [ver(1, 1, title="t", summary="s", keywords=["k"], category_id=3, body_markdown=CODE_A, original=o_md)]
    planned = assert_same(doc(), versions, [CREATED, entry("document.revision_uploaded", 1)])
    assert planned[0]["line_key"] == ("", h(CODE_A), False)
    assert planned[1]["line_key"] == (h(CODE_A), h(CODE_B), False)  # 한쪽이 코드 파일이 아니면 울타리를 둔다
    assert_same(doc(), [{**versions[0], "snapshot": {**versions[0]["snapshot"],
                                                      "original": {**o_md, "original_name": "x.py"}}}], [CREATED])


def test_inline_bodies_in_light_input_are_hashed_too():
    """예전 모양(스냅샷 안에 본문 글)이 섞여 와도 지문으로 바꿔 같은 번호를 낸다."""
    versions = [ver(1, 1, title="t", summary="s", keywords=["k"], category_id=3, body_markdown=CODE_A)]
    ref = reference.build_commits(doc(), versions, [CREATED])
    ldoc, _ = light(doc(), versions)
    assert [c["id"] for c in plan_commits(ldoc, versions, [CREATED])] == [c["id"] for c in ref]


def test_line_key_shapes():
    versions = [ver(1, 1, title="t", summary="s", keywords=["k"], category_id=3, body_markdown=CODE_A),
                ver(2, 2, title="u", summary="s", keywords=["k"], category_id=3, body_markdown=CODE_B)]
    ldoc, lv = light(doc(), versions)
    keys = [c["line_key"] for c in plan_commits(ldoc, lv, [CREATED])]
    assert keys == [("", h(CODE_A), True), (h(CODE_A), h(CODE_B), True), None]  # 마지막은 제목만 바뀜
    planned = plan_commits(ldoc, lv, [CREATED])
    assert planned[0]["added_lines"] is None and planned[2]["added_lines"] == 0  # 셀 것이 없으면 바로 0
    assert count_lines(("", h(CODE_A), True), None, CODE_A) == (2, 0)
    assert count_lines(("", h(CODE_A), False), None, CODE_A) == (4, 0)
    assert count_lines((h(CODE_A), h(CODE_B), True), CODE_A, CODE_B) == (2, 1)
    assert count_lines((EMPTY_HASH, h("a\nb"), False), "", "a\nb") == (2, 0)


def test_apply_line_counts_leaves_unknown_keys_alone():
    ldoc, lv = light(doc(), [])
    planned = plan_commits(ldoc, lv, [CREATED])
    apply_line_counts(planned, {})
    assert planned[0]["added_lines"] is None
    apply_line_counts(planned, {planned[0]["line_key"]: (5, 0)})
    assert (planned[0]["added_lines"], planned[0]["removed_lines"]) == (5, 0)


def _random_history(rng: random.Random):
    bodies = [CODE_A, CODE_B, "", "가\n나\n다", "가\n나\r\n라\n", "```js\nx\n```", "```python\n```\n", "a"]
    names = ["x.py", "x.md", "y.js", None]
    actions = ["document.updated", "document.analyzed", "document.version_restored", "document.revision_uploaded"]
    n = rng.randint(0, 8)
    versions, audit = [], [CREATED] if rng.random() < 0.9 else []
    for i in range(1, n + 1):
        kind = rng.choice(["user", "ai", "system"])
        snap = {"title": rng.choice(["t", "u", None]), "summary": rng.choice(["s", "AI"]),
                "keywords": rng.choice([["k"], [], ["k", "z"]]), "category_id": rng.choice([3, 5, None])}
        if rng.random() < 0.6:
            snap["body_markdown"] = rng.choice(bodies)
        if rng.random() < 0.4:
            name = rng.choice(names)
            snap["original"] = None if name is None else {"content_hash": f"f{rng.randint(0, 3)}", "original_name": name,
                                                          "mime": None, "size_bytes": 1}
        minute = i * rng.choice([1, 2])
        versions.append(ver(i * rng.choice([1, 1, 2]) + 10 * i, minute, kind=kind,
                            change_set_id=rng.choice([None, 7]), **snap))
        if rng.random() < 0.7:
            audit.append(entry(rng.choice(actions), minute))
        if rng.random() < 0.1:
            audit.append(entry("change_set.reverted", minute, doc_id=None, documents=[11, 12]))
    marks = {v["version_no"]: {"authored_at": at(-1000 + v["version_no"]), "note": "n"}
             for v in versions if rng.random() < 0.3}
    if rng.random() < 0.3:
        marks[0] = {"authored_at": None, "note": "only note"}
    d = doc(markdown=rng.choice([*bodies, None]), title=rng.choice(["t", "지금"]),
            original_name=rng.choice(["x.py", "x.md"]), kind=rng.choice(["file", "file", "memo", "paper"]))
    return d, versions, audit, marks


def test_many_random_histories_match_the_reference():
    rng = random.Random(20261201)
    for _ in range(400):
        assert_same(*_random_history(rng))
