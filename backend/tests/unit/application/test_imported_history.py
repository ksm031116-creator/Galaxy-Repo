"""FR114 가져온 이력: 소유자만, 검증, 표시 저장, AI 건너뛰기 작업, 변경 목록의 정렬과 cursor (메모리 가짜 저장소)."""
import io
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from app.application.errors import AppError
from app.application.ingest.intake import IntakeService
from app.domain import permissions
from tests.unit.application.test_object_store import FakeObjects
from tests.unit.application.test_revisions_yggdrasil import Uow, env, revise  # noqa: F401
from tests.unit.fakes import ACTOR, FakeBlobs, Store, now

OWNER = replace(ACTOR, role="owner")
MEMBER = replace(ACTOR, account_id=2, login_id="member", role="member")
AUG = "2026-08-15T19:10:00+09:00"  # = 2026-08-15T10:10:00Z


def make_intake(store=None, blobs=None):
    store, blobs = store or Store(), blobs or FakeBlobs()
    store.objects, store.clock = FakeObjects(), now()
    return store, IntakeService(lambda: Uow(store), blobs)


def put(svc, name="x.py", data=b"x = 1\n", actor=OWNER, **form):
    return svc.upload_file(actor, name, "text/x-python", io.BytesIO(data), **form)


def test_import_history_is_an_owner_only_action():
    assert permissions.can("owner", "documents.import_history")
    assert not permissions.can("member", "documents.import_history") and not permissions.can(None, "documents.import_history")


# --- 파일 올리기 ---

def test_owner_upload_saves_a_mark_with_version_zero_and_records_real_audit_time():
    store, svc = make_intake()
    r = put(svc, authored_at=AUG, note="  lab/x_ORIG.py ", analyze="false")
    doc_id = r["document"]["id"]
    assert store.marks[(doc_id, 0)] == {"authored_at": datetime(2026, 8, 15, 10, 10, tzinfo=timezone.utc),
                                        "note": "lab/x_ORIG.py"}
    created = store.audit[-1]
    assert created["action"] == "document.created"
    assert created["detail"]["authored_at"] == "2026-08-15T10:10:00Z" and created["detail"]["note"] == "lab/x_ORIG.py"
    job = store.jobs[-1]
    assert job["kind"] == "convert" and job["payload"] == {"document_id": doc_id, "analyze": False}


def test_without_form_fields_nothing_changes():
    store, svc = make_intake()
    r = put(svc)
    assert store.marks == {} and store.jobs[-1]["payload"] == {"document_id": r["document"]["id"]}
    assert "authored_at" not in store.audit[-1]["detail"]


def test_analyze_true_and_analyze_only_make_no_mark_row():
    store, svc = make_intake()
    a = put(svc, "a.py", b"a\n", analyze="true")
    b = put(svc, "b.py", b"b\n", analyze="false")
    assert store.marks == {}
    payloads = {j["document_id"]: j["payload"] for j in store.jobs}
    assert payloads[a["document"]["id"]] == {"document_id": a["document"]["id"]}
    assert payloads[b["document"]["id"]]["analyze"] is False


def test_member_cannot_use_any_of_the_three_fields():
    store, svc = make_intake()
    for form in ({"authored_at": AUG}, {"note": "n"}, {"analyze": "false"}):
        with pytest.raises(AppError) as e:
            put(svc, actor=MEMBER, **form)
        assert e.value.code == "auth.forbidden"
    assert store.docs == {} and store.marks == {} and store.jobs == []
    assert put(svc, actor=MEMBER)["result"] == "created"  # 항목을 안 주면 팀원도 올린다


def test_future_time_bad_time_and_long_note_are_refused_before_anything_is_stored():
    store, svc = make_intake()
    future = (now() + timedelta(minutes=6)).isoformat()
    for form, field in (({"authored_at": future}, "authored_at"), ({"authored_at": "어제"}, "authored_at"),
                        ({"note": "가" * 201}, "note"), ({"analyze": "maybe"}, "analyze")):
        with pytest.raises(AppError) as e:
            put(svc, **form)
        assert e.value.code == "request.invalid" and e.value.detail == {"field": field}
    assert store.docs == {} and store.audit == []
    assert put(svc, authored_at=(now() + timedelta(minutes=4)).isoformat())["result"] == "created"


def test_duplicate_upload_creates_no_mark_and_no_job():
    store, svc = make_intake()
    put(svc, note="처음")
    jobs, marks = len(store.jobs), dict(store.marks)
    again = put(svc, authored_at=AUG, note="두 번째", analyze="false")
    assert again["result"] == "duplicate"
    assert store.marks == marks and len(store.jobs) == jobs and len(store.audit) == 1


def test_same_fields_apply_to_every_file_of_a_request():
    store, svc = make_intake()
    ids = [put(svc, n, d, authored_at=AUG, note="묶음")["document"]["id"] for n, d in (("a.py", b"a\n"), ("b.py", b"b\n"))]
    assert all(store.marks[(i, 0)]["note"] == "묶음" for i in ids)


# --- 새 버전 올리기 ---

def test_revision_mark_uses_the_new_version_row_and_skips_analysis_when_asked(env):  # noqa: F811
    store, blobs, docs, revisions, versions, q, i, advance = env
    advance()
    revisions.upload(OWNER, i, "a2.py", None, io.BytesIO(b"print(2)\n"), authored_at=AUG, note="a_fix.py", analyze="false")
    version_no = store.versions[-1]["version_no"]
    assert store.marks[(i, version_no)]["note"] == "a_fix.py"
    assert store.audit[-1]["action"] == "document.revision_uploaded" and store.audit[-1]["detail"]["note"] == "a_fix.py"
    assert store.jobs[-1]["payload"] == {"document_id": i, "analyze": False}
    newest = q.log(document_id=i)["items"][-1]  # 원래 시각 8월 15일이라 가장 오래된 줄이다
    assert newest["at"] == "2026-08-15T10:10:00Z" and newest["note"] == "a_fix.py" and newest["recorded_at"]


def test_revision_member_refused_and_nothing_changes(env):  # noqa: F811
    store, blobs, docs, revisions, versions, q, i, advance = env
    before = (len(store.versions), len(store.jobs), dict(store.docs[i]))
    with pytest.raises(AppError) as e:
        revisions.upload(MEMBER, i, "a2.py", None, io.BytesIO(b"print(2)\n"), note="x")
    assert e.value.code == "auth.forbidden"
    assert (len(store.versions), len(store.jobs), store.docs[i]) == before
    with pytest.raises(AppError) as e:
        revisions.upload(OWNER, i, "a2.py", None, io.BytesIO(b"print(2)\n"), authored_at="내일")
    assert e.value.code == "request.invalid" and len(store.versions) == before[0]


def test_revision_without_fields_keeps_the_plain_payload(env):  # noqa: F811
    store, blobs, docs, revisions, versions, q, i, advance = env
    revise(env, b"print(3)\n")
    assert store.jobs[-1]["payload"] == {"document_id": i} and store.marks == {}


# --- 변경 목록의 정렬과 cursor ---

def _all_pages(q, limit):
    seen, cursor = [], None
    while True:
        page = q.log(limit=limit, cursor=cursor)
        seen += [(c["document_id"], c["seq"]) for c in page["items"]]
        cursor = page["next_cursor"]
        if cursor is None:
            return seen


def test_log_is_ordered_by_displayed_time_with_ties_broken_by_document_then_seq(env):  # noqa: F811
    store, blobs, docs, revisions, versions, q, i, advance = env
    svc = IntakeService(lambda: Uow(store), blobs)
    a = put(svc, "b.py", b"b\n", authored_at=AUG)["document"]["id"]
    b = put(svc, "c.py", b"c\n", authored_at=AUG)["document"]["id"]
    d = put(svc, "d.py", b"d\n", authored_at="2026-08-14T00:00:00Z")["document"]["id"]
    items = q.log()["items"]
    order = [(c["document_id"], c["seq"]) for c in items]
    assert order[0] == (i, 1)  # 실제 시각(오늘)인 변경이 가장 최근이다
    assert order[1:] == [(b, 1), (a, 1), (d, 1)]  # 같은 시각이면 자료 번호가 큰 것부터
    assert [c["at"] for c in items][1:3] == ["2026-08-15T10:10:00Z"] * 2


def test_cursor_pages_have_no_gaps_or_overlaps_with_mixed_original_times(env):  # noqa: F811
    store, blobs, docs, revisions, versions, q, i, advance = env
    svc = IntakeService(lambda: Uow(store), blobs)
    for n in range(6):
        put(svc, f"f{n}.py", f"v{n}\n".encode(), authored_at=f"2026-08-{10 + n % 3}T00:00:00Z")
    revise(env, b"print(2)\n")
    full = [(c["document_id"], c["seq"]) for c in q.log(limit=200)["items"]]
    assert len(full) == 8 and len(set(full)) == 8
    for size in (1, 2, 3, 5):
        assert _all_pages(q, size) == full


def test_cursor_stays_consistent_when_a_change_with_an_older_time_arrives_between_pages(env):  # noqa: F811
    store, blobs, docs, revisions, versions, q, i, advance = env
    svc = IntakeService(lambda: Uow(store), blobs)
    for n in range(4):
        put(svc, f"f{n}.py", f"v{n}\n".encode(), authored_at=f"2026-08-1{n}T00:00:00Z")
    first = q.log(limit=2)
    shown = [(c["document_id"], c["seq"]) for c in first["items"]]
    middle = put(svc, "late.py", b"late\n", authored_at="2026-08-10T12:00:00Z")["document"]["id"]  # 끼어든다
    rest = _rest(q, first["next_cursor"])
    assert not set(shown) & set(rest)
    assert (middle, 1) in rest and len(shown) + len(rest) == 6


def _rest(q, cursor):
    out = []
    while cursor:
        page = q.log(limit=2, cursor=cursor)
        out += [(c["document_id"], c["seq"]) for c in page["items"]]
        cursor = page["next_cursor"]
    return out


def test_bad_cursors_are_still_refused(env):  # noqa: F811
    q = env[5]
    for bad in ("zzz", "bw=="):
        with pytest.raises(AppError) as e:
            q.log(cursor=bad)
        assert e.value.code == "cursor.invalid"
