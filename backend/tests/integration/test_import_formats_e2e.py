"""FR110~FR113: pptx·xlsx·log 를 올리면 변환되고 검색된다(진짜 앱 + PostgreSQL + 진짜 변환 자식 프로그램 + 가짜 claude)."""
import pytest

from tests import office_samples
from tests.integration.fresh_db import own_db_url  # noqa: F401
from tests.integration.test_full_flow_e2e import POST, make_system, q, search_ids


def upload_bytes(client, name, data):
    r = client.post("/api/documents/files", files=[("files", (name, data, "application/octet-stream"))], headers=POST)
    assert r.status_code == 200, r.text
    return r.json()["items"][0]["document"]["id"]


@pytest.mark.parametrize("kind", ["pptx", "xlsx", "log"])
def test_new_formats_become_done_and_searchable(own_db_url, tmp_path, monkeypatch, kind):
    client, worker, claude, drain = make_system(own_db_url, tmp_path, monkeypatch, token=True)
    worker.scheduler.run_due()
    if kind == "pptx":
        p = tmp_path / "a.pptx"
        office_samples.make_pptx(str(p), [{"title": "굴착기점검", "body": ["유압펌프쏼라 압력"], "notes": "발표노트"}])
        data, name, needle = p.read_bytes(), "회의.pptx", "유압펌프쏼라"
        expect = ["## 슬라이드 1: 굴착기점검", "> 노트: 발표노트"]
    elif kind == "xlsx":
        p = tmp_path / "a.xlsx"
        office_samples.make_xlsx(str(p), [{"name": "측정값", "rows": [["항목", "값"], ["온도쏼라", 36.5]]}])
        data, name, needle = p.read_bytes(), "표.xlsx", "온도쏼라"
        expect = ["## 측정값", "| 온도쏼라 | 36.5 |"]
    else:
        data = "2026-08-15 INFO 도킹쏼라 시작\n2026-08-15 ERROR 실패\n".encode()
        name, needle, expect = "run.log", "도킹쏼라", ["```log"]
    doc = upload_bytes(client, name, data)
    drain(0)
    drain(1)
    status, detail = q(own_db_url, "SELECT status, status_detail FROM documents WHERE id = %s", doc)[0]
    assert (status, detail) == ("done", None)
    text = q(own_db_url, "SELECT markdown FROM document_texts WHERE document_id = %s", doc)[0][0]
    for piece in expect:
        assert piece in text
    ids, _ = search_ids(client, needle)
    assert doc in ids


def test_broken_pptx_fails_with_reason_not_500(own_db_url, tmp_path, monkeypatch):
    client, worker, claude, drain = make_system(own_db_url, tmp_path, monkeypatch, token=False)
    doc = upload_bytes(client, "bad.pptx", b"PK\x03\x04 broken")
    drain(0)
    assert q(own_db_url, "SELECT status, status_detail FROM documents WHERE id = %s", doc) == [
        ("convert_failed", "convert.corrupt")]
    doc2 = upload_bytes(client, "locked.xlsx", b"\xd0\xcf\x11\xe0" + b"\0" * 100)
    drain(0)
    assert q(own_db_url, "SELECT status, status_detail FROM documents WHERE id = %s", doc2) == [
        ("convert_failed", "convert.encrypted")]
