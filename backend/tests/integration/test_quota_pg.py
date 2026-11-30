"""토큰 한도와 다단계 카테고리: PostgreSQL 저장소와 accounts 모드 앱 전체(대본대로 답하는 가짜 claude, 시계 바꿔 끼우기).

진짜 Claude는 부르지 않는다. 시계는 먼 미래(2030)로 고정해, 데이터베이스 시각을 쓰는 기본 예약 일이 대기 작업을 일찍 풀지 못하게 한다.
"""
import json
import re
from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.adapters.inbound.http.app import create_app
from app.adapters.inbound.worker.main import build_worker
from app.adapters.outbound.postgres.owner import ensure_owner
from app.adapters.outbound.postgres.repositories import REPOSITORY_FACTORIES
from app.adapters.outbound.postgres.unit_of_work import PostgresUnitOfWork
from app.application.ports.ingest import ProcessResult
from app.bootstrap.container import build_container
from app.bootstrap.features import search_ai
from app.bootstrap.settings import load_settings
from app.domain import quota
from tests.integration.fresh_db import own_db_url  # noqa: F401

GET = {"host": "127.0.0.1:8000"}
POST = {"host": "127.0.0.1:8000", "origin": "http://127.0.0.1:8000", "x-requested-with": "galaxy-archive"}
TUESDAY_NOON_KST = datetime(2030, 3, 5, 3, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _clean(own_db_url):
    with psycopg.connect(own_db_url) as c:
        for table in ("sessions", "jobs", "documents", "change_items", "change_sets", "app_settings", "ai_usage"):
            c.execute(f"DELETE FROM {table}")
        c.execute("DELETE FROM accounts WHERE role <> 'owner'")
        c.execute("DELETE FROM categories WHERE created_by_kind <> 'system'")
        ensure_owner(c, "owner")
        c.execute("UPDATE accounts SET status='setup_pending', password_hash=NULL, failed_logins=0, locked_until=NULL")
        c.commit()


def make_uow(url):
    return lambda: PostgresUnitOfWork(lambda: psycopg.connect(url), REPOSITORY_FACTORIES)


def q(url, sql, *params):
    with psycopg.connect(url) as c:
        return c.execute(sql, params).fetchall()


# ---------------------------------------------------------------- 저장소 ----

def test_usage_store_sums_by_account_member_total_and_korea_day(own_db_url):
    uow = make_uow(own_db_url)
    with psycopg.connect(own_db_url) as c:
        owner = c.execute("SELECT id FROM accounts WHERE role='owner'").fetchone()[0]
        kim = c.execute("INSERT INTO accounts (login_id, role, status) VALUES ('kim','member','approved') RETURNING id"
                        ).fetchone()[0]
        lee = c.execute("INSERT INTO accounts (login_id, role, status) VALUES ('lee','member','approved') RETURNING id"
                        ).fetchone()[0]
        c.commit()
    now = TUESDAY_NOON_KST
    start, end, week = quota.day_start(now), quota.next_reset(now), quota.week_start(now)
    with uow() as u:
        s = u.analysis_store
        s.record_usage(1, kim, "analyze", "m", 100, 20, 5, False, now)
        s.record_usage(2, kim, "answer", "m", 10, 5, 5, True, end - timedelta(seconds=1))  # 자정 직전
        s.record_usage(3, kim, "answer", "m", 1000, 0, 5, False, end)  # 자정 정각은 다음 날
        s.record_usage(4, kim, "answer", "m", 7, 0, 5, False, start - timedelta(seconds=1))  # 어제 밤(같은 주)
        s.record_usage(5, lee, "analyze", "m", 50, 50, 5, False, now)
        s.record_usage(6, owner, "category_review", "m", 9999, 1, 5, False, now)
    with uow() as u:
        us = u.usage
        assert us.account_role(owner) == "owner" and us.account_role(kim) == "member" and us.account_role(None) is None
        assert us.used_by_account(kim, start, end) == 135  # 120 + 15
        assert us.used_by_account(kim, end, end + timedelta(days=1)) == 1000
        assert us.used_by_members(start, end) == 235  # kim 135 + lee 100, 소유자 제외
        rows = {r.login_id: r for r in us.by_account(start, week, end)}
        assert (rows["kim"].used_today, rows["kim"].used_week) == (135, 142)
        assert (rows["lee"].used_today, rows["lee"].used_week) == (100, 100)
        assert rows["owner"].used_today == 10_000 and rows["owner"].role == "owner"
        assert list(us.by_account(start, week, end))[0].login_id == "owner"
    assert q(own_db_url, "SELECT counted_tokens FROM ai_usage WHERE job_id = 1")[0][0] == 120


def test_record_usage_without_a_time_uses_the_database_clock(own_db_url):
    with make_uow(own_db_url)() as u:
        u.analysis_store.record_usage(None, None, "answer", None, 1, 1, 0, True)
    assert q(own_db_url, "SELECT at > now() - interval '1 minute' FROM ai_usage")[0][0] is True


def test_nested_categories_children_documents_and_job_release(own_db_url):
    uow = make_uow(own_db_url)
    with uow() as u:
        s = u.analysis_store
        top = s.create_category("마케팅", None, 1, (0.0, 0.0, 0.0), 0)
        sub = s.create_category("브랜드", "하위", 2, (70.0, 0.0, 0.0), 0, top, 2)
        assert s.create_category("겹침", None, 2, (0, 0, 0), 0) is None  # 같은 자리 번호
        by_id = {c.id: c for c in s.active_categories()}
        assert (by_id[sub].parent_id, by_id[sub].depth, by_id[top].parent_id, by_id[top].depth) == (top, 2, None, 1)
    with psycopg.connect(own_db_url) as c:
        ids = []
        for i, locked in enumerate([False, False, True]):
            ids.append(c.execute(
                "INSERT INTO documents (kind, original_name, content_hash, title, category_id, category_locked)"
                " VALUES ('file', %s, %s, %s, %s, %s) RETURNING id", (f"f{i}", f"h{i}", f"t{i}", top, locked)
            ).fetchone()[0])
        c.commit()
    with uow() as u:
        s = u.analysis_store
        assert [d[0] for d in s.list_category_documents(top, 10)] == [ids[1], ids[0]]  # 잠긴 것은 뺀다
        moved = s.move_documents(ids, top, sub)
        assert [m[0] for m in moved] == [ids[0], ids[1]]  # 잠긴 자료는 옮기지 않는다
    assert q(own_db_url, "SELECT category_id FROM documents WHERE id = %s", ids[2])[0][0] == top
    # 작업 풀기: 시각이 지난 것만, 이유로도
    with uow() as u:
        a = u.ai_jobs.enqueue("analyze", "ai", {})
        b = u.ai_jobs.enqueue("analyze", "ai", {})
        c_ = u.ai_jobs.enqueue("analyze", "ai", {})
        now = TUESDAY_NOON_KST
        u.ai_jobs.defer(a, now + timedelta(hours=1), waiting_quota=True, uncount_attempt=True, last_error="ai.quota: x")
        u.ai_jobs.defer(b, now + timedelta(hours=9), waiting_quota=True, uncount_attempt=True,
                        last_error="ai.member_disabled: x")
        u.ai_jobs.defer(c_, now + timedelta(hours=9), waiting_quota=True, uncount_attempt=True, last_error="ai.timeout")
    with uow() as u:
        assert u.ai_jobs.release_waiting_due(now + timedelta(minutes=59)) == 0
        assert u.ai_jobs.release_waiting_due(now + timedelta(hours=1)) == 1
        assert u.ai_jobs.release_waiting_for(("ai.quota", "ai.member_disabled")) == 1  # a는 이미 풀렸다
    states = dict(q(own_db_url, "SELECT id, status FROM jobs ORDER BY id"))
    assert states[a] == "queued" and states[b] == "queued" and states[c_] == "waiting_quota"
    assert q(own_db_url, "SELECT run_after <= now() FROM jobs WHERE id = %s", a)[0][0] is True


# ---------------------------------------------------------------- 앱 전체 ----

class ScriptedClaude:
    """답의 틀을 보고 정해 둔 답을 돌려준다. 한 번에 보낸 글 321, 받은 글 45 토큰(합 366)."""

    def __init__(self):
        self.calls = []

    def run(self, args, *, timeout, memory_limit_bytes=None, env=None, cwd=None, stdin=None):
        props = json.loads(args[args.index("--json-schema") + 1])["properties"]
        text = stdin.decode("utf-8")
        self.calls.append(next(iter(props)))
        if "found" in props:
            m = re.search(r"PASSAGES:\n<<<DATA (\w+)>>>\n(.*?)\n<<<END DATA \1>>>", text, re.DOTALL)
            first = json.loads(m.group(2))[0]
            data = {"found": True, "answer": "답", "citations": [{"chunk_id": first["chunk_id"],
                                                                 "quote": first["text"][:30]}]}
        elif "actions" in props:
            data = {"actions": []}
        else:
            data = {"title": "화성 기록", "summary": "화성 관측 기록이다.", "keywords": ["화성"], "category_id": None,
                    "new_category_path": ["천문학", "화성"], "new_category_description": "화성 관측", "reason": "화성 관측 기록"}
        env_ = {"type": "result", "subtype": "success", "is_error": False, "duration_ms": 12, "structured_output": data,
                "usage": {"input_tokens": 321, "output_tokens": 45}}
        return ProcessResult(0, json.dumps(env_, ensure_ascii=False).encode(), b"")


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


@pytest.fixture
def system(own_db_url, tmp_path, monkeypatch):
    monkeypatch.setenv("GA_EMBEDDER", "fake")
    monkeypatch.setenv("GA_AUTH_MODE", "accounts")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "e2e-fake-token-not-real")
    claude, clock = ScriptedClaude(), Clock(TUESDAY_NOON_KST)
    monkeypatch.setattr(search_ai, "SubprocessRunner", lambda: claude)
    monkeypatch.setattr(search_ai, "utc_now", clock)
    env = {"DATABASE_URL": own_db_url, "ORIGINALS_DIR": str(tmp_path / "orig"), "MODELS_DIR": str(tmp_path / "m"),
           "CLAUDE_CODE_OAUTH_TOKEN": "e2e-fake-token-not-real"}
    container = build_container(load_settings(env))
    app = create_app(container)
    worker = build_worker(container.settings, container)

    class S:
        pass

    s = S()
    s.url, s.app, s.claude, s.clock, s.worker = own_db_url, app, claude, clock, worker
    s.client = lambda: TestClient(app, base_url="http://127.0.0.1:8000")
    s.drain = lambda lane: _drain(worker, lane)
    return s


def _drain(worker, lane):
    n = 0
    while worker.lanes[lane].run_once():
        n += 1
    return n


def login_owner_and_member(system, capsys):
    with system.client():
        code = re.search(r"code: (\S+)", capsys.readouterr().out).group(1)
    owner, kim = system.client(), system.client()
    assert owner.post("/api/setup", headers=POST, json={"setup_code": code, "password": "ownerpass1"}).status_code == 204
    assert kim.post("/api/auth/register", headers=POST, json={"login_id": "kim", "password": "password1"}
                    ).status_code == 202
    kid = next(i["id"] for i in owner.get("/api/admin/accounts", headers=GET).json()["items"] if i["login_id"] == "kim")
    assert owner.post(f"/api/admin/accounts/{kid}/approve", headers=POST).status_code == 204
    assert kim.post("/api/auth/login", headers=POST, json={"login_id": "kim", "password": "password1"}
                    ).status_code == 204
    return owner, kim, kid


def upload(client, name):
    r = client.post("/api/documents/files", headers=POST,
                    files=[("files", (name, f"# {name}\n\n{name} 화성 탐사 기록".encode(), "text/markdown"))])
    assert r.status_code == 200, r.text
    return r.json()["items"][0]["document"]["id"]


def doc_state(url, doc):
    return q(url, "SELECT status, status_detail FROM documents WHERE id = %s", doc)[0]


def test_member_uploads_until_the_allowance_is_gone_then_waits_and_runs_after_korea_midnight(system, capsys):
    owner, kim, kid = login_owner_and_member(system, capsys)
    url = system.url

    # 설정: 소유자만, 검사 결과는 오류 코드와 칸 이름
    assert kim.get("/api/admin/settings", headers=GET).json()["error"]["code"] == "auth.forbidden"
    assert kim.patch("/api/admin/settings", headers=POST, json={"member_ai_enabled": False}).status_code == 403
    assert owner.get("/api/admin/settings", headers=GET).json() == {
        "member_ai_enabled": True, "member_daily_tokens": 150000, "team_daily_tokens": 400000,
        "per_request_tokens": 40000}
    bad = owner.patch("/api/admin/settings", headers=POST, json={"per_request_tokens": 150001})
    assert bad.status_code == 400 and bad.json() == {"error": {"code": "input.invalid",
                                                               "detail": {"field": "per_request_tokens"}}}
    ok = owner.patch("/api/admin/settings", headers=POST,
                     json={"per_request_tokens": 1000, "member_daily_tokens": 1000, "team_daily_tokens": 5000})
    assert ok.status_code == 200 and ok.json()["member_daily_tokens"] == 1000
    change = q(url, "SELECT detail FROM audit_log WHERE action = 'settings.changed' ORDER BY id DESC LIMIT 1")[0][0]
    assert change["before"]["member_daily_tokens"] == 150000 and change["after"]["member_daily_tokens"] == 1000

    system.worker.scheduler.run_due()  # ai.token_present
    docs = [upload(kim, f"mars{i}.md") for i in range(4)]
    system.drain(0)
    assert system.drain(1) == 4  # 셋은 정리되고 넷째는 한도에 걸려 미뤄진다
    states = [doc_state(url, d) for d in docs]
    assert [s[0] for s in states] == ["done", "done", "done", "waiting_ai"]
    assert states[3] == ("waiting_ai", "ai.quota")
    job = q(url, "SELECT status, attempts, last_error, run_after FROM jobs WHERE document_id = %s AND kind='analyze'",
            docs[3])[0]
    assert job[0] == "waiting_quota" and job[1] == 0 and job[2].startswith("ai.quota")  # 횟수에 세지 않았다
    assert job[3] == quota.next_reset(TUESDAY_NOON_KST)
    assert system.claude.calls.count("title") == 3

    # 다단계 카테고리: 천문학 > 화성, 둘째·셋째는 다시 쓴다
    cats = {c["name"]: c for c in owner.get("/api/categories", headers=GET).json()["items"]}
    assert (cats["천문학"]["depth"], cats["천문학"]["parent_id"]) == (1, None)
    assert (cats["화성"]["depth"], cats["화성"]["parent_id"]) == (2, cats["천문학"]["id"])
    assert cats["화성"]["color_index"] == cats["천문학"]["color_index"] and cats["화성"]["document_count"] == 3
    assert cats["천문학"]["document_count"] == 0 and cats["화성"]["is_new"] is True
    detail = kim.get(f"/api/documents/{docs[0]}", headers=GET).json()
    assert [p["name"] for p in detail["category"]["path"]] == ["천문학", "화성"]
    assert detail["category_reason"] == "화성 관측 기록"
    galaxy = {c["name"]: c for c in owner.get("/api/galaxy", headers=GET).json()["categories"]}
    assert galaxy["화성"]["parent_id"] == galaxy["천문학"]["id"]
    near = ((galaxy["화성"]["center"][0] - galaxy["천문학"]["center"][0]) ** 2
            + (galaxy["화성"]["center"][2] - galaxy["천문학"]["center"][2]) ** 2) ** 0.5
    assert 0 < near <= 70.0 + 1e-6

    # 팀원은 한도를 넘었지만 보기·검색은 된다. 남은 양과 이유가 보인다
    use = kim.get("/api/usage", headers=GET).json()
    assert use == {"me": {"used_today": 1098, "limit_per_day": 1000, "remaining": 0, "unlimited": False},
                   "team": None, "by_account": None}
    assert kim.get("/api/status", headers=GET).json()["ai"] == {"available": False, "reason": "ai.quota"}
    assert owner.get("/api/status", headers=GET).json()["ai"] == {"available": True, "reason": None}
    assert kim.get(f"/api/documents/{docs[3]}", headers=GET).status_code == 200
    assert kim.get("/api/search", params={"q": "mars3"}, headers=GET).status_code == 200
    refused = kim.post("/api/answers", headers=POST, json={"question": "화성 기록은?"})
    assert refused.status_code == 429 and refused.json()["error"]["code"] == "ai.quota_exceeded"
    admin_view = owner.get("/api/usage", headers=GET).json()
    assert admin_view["me"]["unlimited"] is True and admin_view["team"] == {"used_today": 1098, "limit_per_day": 5000}
    kim_row = next(r for r in admin_view["by_account"] if r["account"]["login_id"] == "kim")
    assert (kim_row["used_today"], kim_row["used_week"]) == (1098, 1098)
    assert q(url, "SELECT count(*) FROM ai_usage WHERE account_id = %s", kid)[0][0] == 3

    # 자정 직전에는 아직 기다린다
    system.clock.now = quota.next_reset(TUESDAY_NOON_KST) - timedelta(seconds=1)
    system.worker.scheduler.run_due()
    assert system.drain(1) == 0 and doc_state(url, docs[3]) == ("waiting_ai", "ai.quota")
    # 한국 시간 자정이 지나면 자동으로 처리된다
    system.clock.now = quota.next_reset(TUESDAY_NOON_KST)
    system.worker.scheduler.run_due()
    assert system.drain(1) == 1
    assert doc_state(url, docs[3]) == ("done", None)
    use = kim.get("/api/usage", headers=GET).json()["me"]
    assert (use["used_today"], use["remaining"]) == (366, 634)
    week_row = next(r for r in owner.get("/api/usage", headers=GET).json()["by_account"]
                    if r["account"]["login_id"] == "kim")
    assert (week_row["used_today"], week_row["used_week"]) == (366, 1464)
    assert kim.get("/api/status", headers=GET).json()["ai"]["available"] is True


def test_owner_turns_member_ai_off_answers_are_refused_and_owner_processes_on_behalf(system, capsys):
    owner, kim, kid = login_owner_and_member(system, capsys)
    url = system.url
    system.worker.scheduler.run_due()
    changed_before = q(url, "SELECT count(*) FROM audit_log WHERE action = 'settings.changed'")[0][0]

    r = owner.patch("/api/admin/settings", headers=POST, json={"member_ai_enabled": False})
    assert r.status_code == 200 and r.json()["member_ai_enabled"] is False
    refused = kim.post("/api/answers", headers=POST, json={"question": "화성?"})
    assert refused.status_code == 403 and refused.json() == {"error": {"code": "ai.member_disabled", "detail": {}}}
    assert kim.get("/api/status", headers=GET).json()["ai"] == {"available": False, "reason": "ai.member_disabled"}
    # 소유자는 그대로 쓴다
    assert owner.post("/api/answers", headers=POST, json={"question": "화성?"}).status_code == 202

    first, second = upload(kim, "a.md"), upload(kim, "b.md")
    system.drain(0)
    system.drain(1)  # 소유자의 답변은 처리되고, 팀원 자료 둘은 기다린다
    assert doc_state(url, first) == ("waiting_ai", "ai.member_disabled")
    assert doc_state(url, second) == ("waiting_ai", "ai.member_disabled")
    assert q(url, "SELECT count(*) FROM ai_usage WHERE account_id = %s", kid)[0][0] == 0

    # 소유자가 하나를 대신 처리한다: 소유자 사용량, 기록에는 팀원을 위해 한 일로 남는다
    assert owner.post(f"/api/documents/{first}/reanalyze", headers=POST).status_code == 202
    assert system.drain(1) == 1
    assert doc_state(url, first) == ("done", None)
    owner_id = q(url, "SELECT id FROM accounts WHERE role = 'owner'")[0][0]
    assert q(url, "SELECT count(*) FROM ai_usage WHERE account_id = %s AND purpose = 'analyze'", owner_id)[0][0] == 1
    on_behalf = q(url, "SELECT actor_login_id, on_behalf_of, detail FROM audit_log WHERE action = 'document.analyzed'"
                       " AND target_id = %s", first)[0]
    assert on_behalf[0] == "owner" and on_behalf[1] == "kim" and on_behalf[2]["on_behalf"] is True
    req = q(url, "SELECT detail FROM audit_log WHERE action = 'document.reanalyze_requested' ORDER BY id DESC LIMIT 1")[0][0]
    assert req == {"on_behalf": True, "uploader": "kim"}

    # 다시 켜면 기다리던 나머지가 바로 풀려 팀원 사용량으로 처리된다
    assert owner.patch("/api/admin/settings", headers=POST, json={"member_ai_enabled": True}).status_code == 200
    assert system.drain(1) >= 1
    assert doc_state(url, second) == ("done", None)
    assert q(url, "SELECT count(*) FROM ai_usage WHERE account_id = %s", kid)[0][0] == 1
    assert kim.post("/api/answers", headers=POST, json={"question": "화성?"}).status_code == 202
    answer_job = q(url, "SELECT requested_by FROM jobs WHERE kind='answer' ORDER BY id DESC LIMIT 1")[0][0]
    assert answer_job == kid  # 묻는 사람 몫으로 센다
    # 다시 켠 것도 로그에 남는다
    assert q(url, "SELECT count(*) FROM audit_log WHERE action = 'settings.changed'")[0][0] == changed_before + 2


def test_category_review_split_through_postgres_keeps_stars_and_locked_documents(system, capsys):
    owner, _, _ = login_owner_and_member(system, capsys)
    url = system.url
    with psycopg.connect(url) as c:
        top = c.execute("INSERT INTO categories (name, description, depth, slot_index, center_x, center_y, center_z,"
                        " color_index, created_by_kind) VALUES ('큰 분류','d',1,1,10,0,10,3,'ai') RETURNING id"
                        ).fetchone()[0]
        c.execute("INSERT INTO categories (name, description, slot_index, color_index, created_by_kind)"
                  " VALUES ('여행','d',2,1,'ai')")  # 점검은 카테고리가 둘 이상일 때만 Claude를 부른다
        ids = []
        for i in range(25):
            d = c.execute("INSERT INTO documents (kind, original_name, content_hash, title, category_id, category_locked)"
                          " VALUES ('memo', %s, %s, %s, %s, %s) RETURNING id",
                          (f"m{i}", f"split{i}", f"자료 {i}", top, i == 0)).fetchone()[0]
            c.execute("INSERT INTO star_positions (document_id, x, y, z) VALUES (%s, %s, 0, 0)", (d, float(i)))
            ids.append(d)
        c.commit()
    stars_before = q(url, "SELECT document_id, x, y, z FROM star_positions ORDER BY document_id")

    answer = {"actions": [{"type": "split", "category_ids": [top], "into_id": None, "new_name": None,
                           "reason": "나눈다", "groups": [
                               {"name": "앞쪽", "description": "앞", "document_ids": ids[:10]},  # ids[0]은 잠김
                               {"name": "뒤쪽", "description": "뒤", "document_ids": ids[10:]}]}]}

    def fake_run(args, **kw):
        env_ = {"type": "result", "subtype": "success", "is_error": False, "duration_ms": 1,
                "structured_output": answer, "usage": {"input_tokens": 10, "output_tokens": 5}}
        return ProcessResult(0, json.dumps(env_).encode(), b"")

    system.claude.run = lambda args, **kw: fake_run(args, **kw)
    with psycopg.connect(url) as c:
        c.execute("INSERT INTO jobs (kind, lane, payload, requested_by) VALUES ('category_review', 'ai', '{}',"
                  " (SELECT id FROM accounts WHERE role='owner'))")
        c.commit()
    assert system.drain(1) == 1
    kids = q(url, "SELECT id, name, depth, color_index, center_x FROM categories WHERE parent_id = %s ORDER BY id", top)
    assert [(k[1], k[2], k[3]) for k in kids] == [("앞쪽", 2, 3), ("뒤쪽", 2, 3)]
    assert q(url, "SELECT category_id FROM documents WHERE id = %s", ids[0])[0][0] == top  # 잠긴 자료는 그대로
    assert {r[0] for r in q(url, "SELECT category_id FROM documents WHERE id = ANY(%s)", ids[1:10])} == {kids[0][0]}
    assert {r[0] for r in q(url, "SELECT category_id FROM documents WHERE id = ANY(%s)", ids[10:])} == {kids[1][0]}
    assert q(url, "SELECT document_id, x, y, z FROM star_positions ORDER BY document_id") == stars_before
    assert q(url, "SELECT count(*) FROM change_sets WHERE kind = 'category_review'")[0][0] == 1
    assert q(url, "SELECT count(*) FROM change_items WHERE field = 'category_id'")[0][0] == 24
    cats = {c["name"]: c for c in owner.get("/api/categories", headers=GET).json()["items"]}
    assert cats["큰 분류"]["document_count"] == 1 and cats["앞쪽"]["document_count"] == 9
    assert q(url, "SELECT count(*) FROM audit_log WHERE action = 'category.split' AND target_id = %s", top)[0][0] == 1


def test_reverting_an_analyze_change_set_with_a_nested_path_restores_the_previous_category(system, capsys):
    owner, _, _ = login_owner_and_member(system, capsys)
    url = system.url
    system.worker.scheduler.run_due()
    with psycopg.connect(url) as c:
        old = c.execute("INSERT INTO categories (name, description, slot_index, color_index, created_by_kind)"
                        " VALUES ('이전 분류','d',1,1,'ai') RETURNING id").fetchone()[0]
        c.commit()
    doc = upload(owner, "revert-me.md")
    system.drain(0)
    with psycopg.connect(url) as c:
        c.execute("UPDATE documents SET category_id = %s WHERE id = %s", (old, doc))
        c.commit()
    assert system.drain(1) == 1
    path = [p["name"] for p in owner.get(f"/api/documents/{doc}", headers=GET).json()["category"]["path"]]
    assert path == ["천문학", "화성"]  # 중첩 경로로 분류되고 새 노드 둘이 만들어졌다
    sets = owner.get("/api/change-sets", headers=GET).json()["items"]
    analyze = next(s for s in sets if s["kind"] == "analyze")
    assert owner.post(f"/api/change-sets/{analyze['id']}/revert", headers=POST).status_code == 204
    assert q(url, "SELECT category_id FROM documents WHERE id = %s", doc)[0][0] == old
    # 만들어진 카테고리는 지우지 않고 그대로 둔다(되돌리기가 의도적으로 건너뛴다)
    assert q(url, "SELECT count(*) FROM categories WHERE name IN ('천문학','화성') AND deleted_at IS NULL")[0][0] == 2


def test_reverting_a_split_review_moves_the_documents_back(system, capsys):
    test_category_review_split_through_postgres_keeps_stars_and_locked_documents(system, capsys)
    owner = system.client()
    assert owner.post("/api/auth/login", headers=POST, json={"login_id": "owner", "password": "ownerpass1"}
                      ).status_code == 204
    url = system.url
    top = q(url, "SELECT id FROM categories WHERE name = '큰 분류'")[0][0]
    review = next(s for s in owner.get("/api/change-sets", headers=GET).json()["items"]
                  if s["kind"] == "category_review")
    assert owner.post(f"/api/change-sets/{review['id']}/revert", headers=POST).status_code == 204
    assert q(url, "SELECT count(*) FROM documents WHERE category_id = %s", top)[0][0] == 25


def test_relayout_keeps_child_categories_near_their_parents(system, capsys):
    owner, _, _ = login_owner_and_member(system, capsys)
    system.worker.scheduler.run_due()
    upload(owner, "relayout.md")
    system.drain(0)
    system.drain(1)
    r = owner.post("/api/galaxy/relayout", headers=POST)
    assert r.status_code == 202
    system.drain(0)
    assert owner.get(f"/api/jobs/{r.json()['job_id']}", headers=GET).json()["status"] == "done"
    galaxy = {c["name"]: c for c in owner.get("/api/galaxy", headers=GET).json()["categories"]}
    parent, child = galaxy["천문학"], galaxy["화성"]
    assert child["parent_id"] == parent["id"]
    near = ((child["center"][0] - parent["center"][0]) ** 2 + (child["center"][2] - parent["center"][2]) ** 2) ** 0.5
    assert 0 < near <= 70.0 + 1e-6
