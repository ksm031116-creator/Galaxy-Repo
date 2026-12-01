"""FR114 가져온 이력을 PostgreSQL 위에서: 원래 시각·메모, AI 건너뛰기, 감사 기록의 시각, 쪽 넘김, 완전 삭제."""
from datetime import datetime, timedelta, timezone

from tests.integration.ygg_support import GET, POST, ygg  # noqa: F401

KST = timezone(timedelta(hours=9))
V1 = b"def dock():\n    return 1\n"
V2 = b"def dock():\n    return 2\n"
V3 = b"def dock():\n    return 3\n\n\nprint(dock())\n"


def stamp(days_ago: int, hour: int) -> datetime:
    base = datetime.now(KST).replace(hour=hour, minute=10, second=0, microsecond=0)
    return base - timedelta(days=days_ago)


def as_utc_z(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def post_file(ygg, path, name, data, form, field="files"):
    r = ygg.client.post(path, headers=POST, data=form, files=[(field, (name, data, "application/octet-stream"))])
    return r


def import_chain(ygg):
    t1, t2, t3 = stamp(100, 19), stamp(99, 9), stamp(98, 14)
    r = post_file(ygg, "/api/documents/files", "dock_ORIG.py", V1,
                  {"authored_at": t1.isoformat(), "note": "lab/dock_ORIG.py", "analyze": "false"})
    assert r.status_code == 200, r.text
    doc = r.json()["items"][0]["document"]["id"]
    ygg.settle()
    r = post_file(ygg, f"/api/documents/{doc}/revisions", "dock_fix.py", V2,
                  {"authored_at": t2.isoformat(), "note": "lab/dock_fix.py", "analyze": "false"}, "file")
    assert r.status_code == 200, r.text
    ygg.settle()
    r = post_file(ygg, f"/api/documents/{doc}/revisions", "dock_fix2.py", V3,
                  {"authored_at": t3.isoformat(), "note": "lab/dock_fix2.py"}, "file")
    assert r.status_code == 200, r.text
    ygg.settle()
    return doc, (t1, t2, t3)


def test_chain_shows_original_times_and_notes_and_analyzes_only_after_the_last(ygg):
    doc, (t1, t2, t3) = import_chain(ygg)
    detail = ygg.client.get(f"/api/documents/{doc}", headers=GET).json()
    assert detail["status"] == "done"
    items = ygg.client.get("/api/yggdrasil/log", params={"document_id": doc}, headers=GET).json()["items"]
    assert [c["action"] for c in items] == ["analyzed", "revision_uploaded", "revision_uploaded", "created"]
    analyzed, third, second, first = items
    assert [first["at"], second["at"], third["at"]] == [as_utc_z(t1), as_utc_z(t2), as_utc_z(t3)]
    assert [first["note"], second["note"], third["note"]] == ["lab/dock_ORIG.py", "lab/dock_fix.py", "lab/dock_fix2.py"]
    assert all(c["recorded_at"] and c["recorded_at"] > c["at"] for c in (first, second, third))
    assert analyzed["note"] is None and analyzed["recorded_at"] is None and analyzed["actor"]["kind"] == "ai"
    assert [c["seq"] for c in (first, second, third, analyzed)] == [1, 2, 3, 4]
    # AI 정리는 마지막 변경 뒤에 한 번만 돌았다
    assert ygg.q("SELECT count(*) FROM audit_log WHERE action = 'document.analyzed' AND target_id = %s", doc)[0][0] == 1
    assert ygg.q("SELECT count(*) FROM jobs WHERE kind = 'analyze' AND document_id = %s", doc)[0][0] == 1
    # 감사 기록의 시각은 오늘이고, 원래 시각과 메모는 detail 에만 있다
    rows = ygg.q("SELECT at, detail FROM audit_log WHERE action IN ('document.created', 'document.revision_uploaded') "
                 "AND target_id = %s ORDER BY id", doc)
    assert len(rows) == 3
    for at, detail_json in rows:
        assert datetime.now(timezone.utc) - at < timedelta(hours=1)
        assert detail_json["note"].startswith("lab/dock") and "authored_at" in detail_json
    assert ygg.q("SELECT count(*) FROM change_marks WHERE document_id = %s", doc)[0][0] == 3


def test_log_is_sorted_by_original_time_and_pages_through_without_gaps(ygg):
    doc, _ = import_chain(ygg)
    ties = stamp(50, 10)
    others = []
    for n in range(3):
        r = post_file(ygg, "/api/documents/files", f"same{n}.py", f"x = {n}\n".encode(),
                      {"authored_at": ties.isoformat(), "analyze": "false"})
        others.append(r.json()["items"][0]["document"]["id"])
    ygg.settle()
    full = ygg.client.get("/api/yggdrasil/log", params={"limit": 200}, headers=GET).json()["items"]
    keys = [(c["at"], c["document_id"], c["seq"]) for c in full]
    assert keys == sorted(keys, reverse=True) and len(keys) == 7
    for size in (1, 2, 3):
        seen, cursor = [], None
        while True:
            params = {"limit": size, **({"cursor": cursor} if cursor else {})}
            page = ygg.client.get("/api/yggdrasil/log", params=params, headers=GET).json()
            seen += [(c["at"], c["document_id"], c["seq"]) for c in page["items"]]
            cursor = page["next_cursor"]
            if not cursor:
                break
        assert seen == keys


def test_unmarked_documents_keep_null_note_and_recorded_at(ygg):
    first = ygg.upload("same.py", V1)
    ygg.settle()
    marked = post_file(ygg, "/api/documents/files", "same_marked.py", V1 + b"# m\n",
                       {"authored_at": stamp(10, 9).isoformat(), "note": "a", "analyze": "false"})
    assert marked.status_code == 200
    ygg.settle()
    plain = ygg.client.get("/api/yggdrasil/log", params={"document_id": first}, headers=GET).json()["items"]
    assert all(c["note"] is None and c["recorded_at"] is None for c in plain)


def test_rejected_values_and_duplicates(ygg):
    future = (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat()
    for form in ({"authored_at": future}, {"authored_at": "어제"}, {"note": "가" * 201}, {"analyze": "x"}):
        r = post_file(ygg, "/api/documents/files", "a.py", V1, form)
        assert r.status_code == 400 and r.json()["error"]["code"] == "request.invalid", form
    assert ygg.q("SELECT count(*) FROM documents")[0][0] == 0
    doc = ygg.upload("a.py", V1)
    ygg.settle()
    again = post_file(ygg, "/api/documents/files", "a.py", V1, {"authored_at": stamp(5, 9).isoformat(), "note": "dup"})
    assert again.json()["items"][0]["result"] == "duplicate"
    assert ygg.q("SELECT count(*) FROM change_marks")[0][0] == 0
    bad = post_file(ygg, f"/api/documents/{doc}/revisions", "a2.py", V2, {"note": "가" * 201}, "file")
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "request.invalid"


def test_skipped_document_can_be_analyzed_later_with_reanalyze(ygg):
    r = post_file(ygg, "/api/documents/files", "late.py", V1, {"analyze": "false"})
    doc = r.json()["items"][0]["document"]["id"]
    ygg.settle()
    detail = ygg.client.get(f"/api/documents/{doc}", headers=GET).json()
    assert detail["status"] == "done" and detail["summary"] is None
    assert ygg.q("SELECT count(*) FROM jobs WHERE kind = 'analyze'")[0][0] == 0
    assert ygg.client.post(f"/api/documents/{doc}/reanalyze", headers=POST).status_code == 202
    ygg.settle()
    after = ygg.client.get(f"/api/documents/{doc}", headers=GET).json()
    assert after["status"] == "done" and after["summary"]


def test_purging_a_document_removes_its_marks(ygg):
    doc, _ = import_chain(ygg)
    assert ygg.q("SELECT count(*) FROM change_marks")[0][0] == 3
    assert ygg.client.delete(f"/api/documents/{doc}", headers=POST).status_code == 204
    assert ygg.q("SELECT count(*) FROM change_marks")[0][0] == 3  # 휴지통에서는 남아 있다(되살릴 수 있다)
    assert ygg.client.delete(f"/api/trash/{doc}", headers=POST).status_code == 204
    assert ygg.q("SELECT count(*) FROM change_marks")[0][0] == 0
