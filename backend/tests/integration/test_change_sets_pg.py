"""FR72: AI 정리 묶음 목록과 통째로 되돌리기. 대본대로 답하는 가짜 `claude` 로 두 자료를 정리한 뒤 되돌린다."""
import psycopg
import pytest

from tests.integration.fresh_db import own_db_url  # noqa: F401
from tests.integration.test_full_flow_e2e import BODY, GET, POST, make_system, q, upload


@pytest.fixture
def world(own_db_url, tmp_path, monkeypatch):  # noqa: F811
    with psycopg.connect(own_db_url) as c:  # 모듈 안에서 공용 데이터베이스를 쓰므로 앞 시험의 자료를 비운다
        for stmt in ("DELETE FROM documents", "DELETE FROM jobs", "DELETE FROM change_items", "DELETE FROM change_sets",
                     "DELETE FROM categories WHERE created_by_kind <> 'system'", "DELETE FROM app_settings"):
            c.execute(stmt)
        c.commit()
    client, worker, claude, drain = make_system(own_db_url, tmp_path, monkeypatch, token=True)
    worker.scheduler.run_due()
    a = upload(client, "first.md", BODY.encode())
    b = upload(client, "second.md", (BODY + "\n둘째 자료\n").encode())
    drain(0)
    assert drain(1) == 2  # 두 자료를 정리한다
    drain(0)  # reindex(meta)
    return client, own_db_url, a, b, drain


def row(url, doc):
    return q(url, "SELECT title, summary, keywords, category_id, category_reason, row_version FROM documents "
                  "WHERE id = %s", doc)[0]


def test_list_then_revert_restores_previous_values(world):
    client, url, a, b, drain = world
    assert row(url, a)[0] == "화성 먼지 폭풍 탐사" and row(url, a)[2] == ["화성", "먼지 폭풍"]
    items = client.get("/api/change-sets", headers=GET).json()["items"]
    assert [i["kind"] for i in items] == ["analyze", "analyze"] and items[0]["id"] > items[1]["id"]
    first = items[1]
    assert first["item_count"] >= 4 and first["reverted_at"] is None and first["actor"]["kind"] == "ai"
    assert first["actor"]["login_id"] is None or isinstance(first["actor"]["login_id"], str)
    assert client.get("/api/change-sets?limit=1", headers=GET).json()["next_cursor"]

    before_versions = row(url, a)[5]
    for item in items:
        assert client.post(f"/api/change-sets/{item['id']}/revert", headers=POST).status_code == 204
    for doc, stem in ((a, "first"), (b, "second")):
        title, summary, keywords, cat, reason, version = row(url, doc)
        assert (title, summary, keywords, reason) == (stem, None, [], None)
        assert q(url, "SELECT name FROM categories WHERE id = %s", cat)[0][0] == "미분류"
    assert row(url, a)[5] == before_versions + 1  # row_version 이 오른다
    assert q(url, "SELECT count(*) FROM change_sets WHERE kind = 'revert'")[0][0] == 2
    assert q(url, "SELECT count(*) FROM audit_log WHERE action = 'change_set.reverted' AND change_set_id IS NOT NULL")[0][0] == 2
    assert q(url, "SELECT count(*) FROM jobs WHERE kind = 'reindex' AND status = 'queued'")[0][0] == 2
    done = client.get("/api/change-sets", headers=GET).json()["items"]
    assert all(i["reverted_at"] for i in done)
    again = client.post(f"/api/change-sets/{items[0]['id']}/revert", headers=POST)
    assert again.status_code == 409 and again.json()["error"]["code"] == "change_set.already_reverted"
    assert client.post("/api/change-sets/9999/revert", headers=POST).status_code == 404
    drain(0)  # reindex 가 문제없이 돈다
    assert client.get(f"/api/documents/{a}", headers=GET).json()["title"] == "first"


def test_revert_skips_what_a_person_changed_or_locked_since(world):
    client, url, a, b, _ = world
    items = client.get("/api/change-sets", headers=GET).json()["items"]
    d = client.get(f"/api/documents/{a}", headers=GET).json()
    r = client.patch(f"/api/documents/{a}", headers=POST, json={"row_version": d["row_version"], "keywords": ["사람"]})
    assert r.status_code == 200
    d = client.get(f"/api/documents/{b}", headers=GET).json()
    client.patch(f"/api/documents/{b}", headers=POST, json={"row_version": d["row_version"], "locks": {"summary": True}})
    for item in items:
        assert client.post(f"/api/change-sets/{item['id']}/revert", headers=POST).status_code == 204
    assert row(url, a)[2] == ["사람"] and row(url, a)[0] == "first"  # 사람이 고친 핵심 단어는 그대로, 나머지는 되돌아간다
    assert row(url, b)[0] == "second" and row(url, b)[1] is not None  # 잠근 요약은 그대로
    skipped = q(url, "SELECT detail->'skipped' FROM audit_log WHERE action = 'change_set.reverted' ORDER BY id")
    reasons = {s["reason"] for (rows,) in skipped for s in rows}
    assert {"changed", "locked"} <= reasons


def test_version_made_by_ai_carries_locks_and_restores_them(world):
    client, url, a, _, _ = world
    versions = client.get(f"/api/documents/{a}/versions", headers=GET).json()["items"]
    assert versions[-1]["changed_by"]["kind"] == "ai" and versions[-1]["change_set_id"]
    snap = client.get(f"/api/documents/{a}/versions/{versions[-1]['version_no']}", headers=GET).json()["snapshot"]
    assert snap["locks"] == {"title": False, "summary": False, "category": False} and "body_markdown" not in snap
    d = client.get(f"/api/documents/{a}", headers=GET).json()
    client.patch(f"/api/documents/{a}", headers=POST, json={"row_version": d["row_version"], "title": "손", "locks": {"summary": True}})
    out = client.post(f"/api/documents/{a}/versions/{versions[-1]['version_no']}/restore", headers=POST).json()
    assert out["title"] == "first" and out["locks"] == {"title": False, "summary": False, "category": False}
    assert out["body_markdown"].startswith("# 탐사 기록")  # 본문 칸이 없는 스냅샷은 본문을 건드리지 않는다
