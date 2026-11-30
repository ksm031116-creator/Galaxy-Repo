"""FR01~FR04 자료 넣기."""
import io

import pytest

from app.application.errors import AppError
from app.application.ingest.intake import IntakeService
from tests.unit.fakes import ACTOR, FakeBlobs, FakeUow, Store


@pytest.fixture
def env():
    store, blobs = Store(), FakeBlobs()
    return store, blobs, IntakeService(lambda: FakeUow(store), blobs, max_bytes=100)


def up(svc, name="보고서.pdf", data=b"%PDF-1.4 hello"):
    return svc.upload_file(ACTOR, name, "application/pdf", io.BytesIO(data))


def test_upload_creates_document_audit_and_job_together(env):
    store, blobs, svc = env
    r = up(svc)
    assert r["result"] == "created" and r["error_code"] is None
    doc = r["document"]
    assert doc["status"] == "queued" and doc["title"] == "보고서" and doc["kind"] == "file"
    assert doc["category"]["name"] == "미분류" and doc["summary"] is None and doc["keywords"] == []
    assert [a["action"] for a in store.audit] == ["document.created"]
    assert [(j["kind"], j["lane"]) for j in store.jobs] == [("convert", "ingest")]
    assert len(blobs.files) == 1 and not blobs.temps


def test_same_file_again_is_duplicate_and_creates_nothing(env):
    store, blobs, svc = env
    first = up(svc)
    again = up(svc, name="다른이름.pdf")
    assert again["result"] == "duplicate" and again["document"]["id"] == first["document"]["id"]
    assert len(store.docs) == 1 and len(store.jobs) == 1 and not blobs.temps


def test_file_in_trash_is_reported_as_in_trash(env):
    store, _, svc = env
    first = up(svc)
    store.docs[first["document"]["id"]]["deleted_at"] = store.docs[first["document"]["id"]]["created_at"]
    assert up(svc)["result"] == "in_trash"


def test_too_large_is_rejected_without_leftovers(env):
    store, blobs, svc = env
    r = up(svc, data=b"x" * 101)
    assert r["result"] == "rejected" and r["error_code"] == "upload.too_large" and r["document"] is None
    assert not store.docs and not blobs.files


def test_exactly_at_limit_is_accepted(env):
    assert up(env[2], data=b"%PDF-" + b"x" * 95)["result"] == "created"


def test_empty_file_is_rejected(env):
    store, blobs, svc = env
    r = up(svc, data=b"")
    assert r["error_code"] == "upload.empty" and not blobs.temps and not store.docs


def test_unsupported_type_is_still_accepted(env):
    assert up(env[2], name="a.html", data=b"<html>")["result"] == "created"


def test_name_is_sanitized(env):
    r = up(env[2], name="../x\n.pdf")
    assert r["document"]["original_name"] == "x.pdf"


def test_audit_failure_rolls_back_everything(env):
    store, _, svc = env

    class Boom:
        def append(self, **kw):
            raise RuntimeError("boom")

    def factory():
        u = FakeUow(store)
        u.audit = Boom()
        return u

    svc = IntakeService(factory, env[1], max_bytes=100)
    with pytest.raises(RuntimeError):
        up(svc)
    assert not store.docs and not store.jobs


def test_url_creates_fetch_job(env):
    store, _, svc = env
    doc = svc.add_url(ACTOR, "https://news.example.com/a/b?x=1")
    assert doc["kind"] == "url" and doc["title"] == "news.example.com" and doc["status"] == "queued"
    assert store.jobs[0]["kind"] == "fetch" and store.jobs[0]["payload"]["url"].startswith("https://news")


@pytest.mark.parametrize("url,code", [("ftp://x.com", "url.invalid"), ("", "url.invalid"), ("http://127.0.0.1/", "url.blocked")])
def test_bad_urls(env, url, code):
    with pytest.raises(AppError) as e:
        env[2].add_url(ACTOR, url)
    assert e.value.code == code and not env[0].docs


def test_memo_titles(env):
    store, _, svc = env
    doc = svc.add_memo(ACTOR, None, "  첫 줄 제목\n둘째 줄")
    assert doc["title"] == "첫 줄 제목" and store.jobs[0]["payload"]["text"].startswith("첫 줄")
    assert svc.add_memo(ACTOR, "내 제목", "x")["title"] == "내 제목"


def test_empty_memo(env):
    with pytest.raises(AppError) as e:
        env[2].add_memo(ACTOR, "t", "   ")
    assert e.value.code == "memo.empty"
