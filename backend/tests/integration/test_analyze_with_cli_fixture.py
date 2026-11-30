"""진짜 Claude 어댑터(실행만 가짜) + 진짜 PostgreSQL로 analyze 한 건. 저장본은 S1 전 가정이다."""
import json
from datetime import UTC, datetime
from pathlib import Path

import psycopg

from app.adapters.outbound.claude.cli_runner import ClaudeCliRunner, ClaudeOptions
from app.adapters.outbound.postgres.ai_jobs import PgAiJobStore
from app.adapters.outbound.postgres.repositories import REPOSITORY_FACTORIES
from app.adapters.outbound.postgres.unit_of_work import PostgresUnitOfWork
from app.application.analyze.analyze_document import AnalyzeDocument
from app.application.ports.ingest import ProcessResult
from tests.integration.fresh_db import own_db_url  # noqa: F401  (모듈 전용 시험용 데이터베이스)
from tests.eval.seed import insert_document, owner_id

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "claude"
TOKEN = "sk-ant-oat01-integration-token-xxxxxxxx"


class ReplayCommands:
    def __init__(self, name, returncode=0):
        self.stdout = (FIXTURES / name).read_text(encoding="utf-8")
        self.returncode = returncode
        self.argv = None

    def run(self, argv, *, timeout, memory_limit_bytes=None, env=None, cwd=None, stdin=None):
        self.argv = list(argv)
        return ProcessResult(self.returncode, self.stdout.encode(), b"", False)


def _setup(url):
    with psycopg.connect(url) as c:
        owner = owner_id(c)
        d, _ = insert_document(c, "brand_cases", "# 사례\n\n커피 회사가 브랜드를 바꾼 이야기", ai_title=False,
                               status="analyzing", uploaded_by=owner)
        job = PgAiJobStore(c).enqueue("analyze", "ai", {"document_id": d}, requested_by=owner, document_id=d)
        c.execute("UPDATE jobs SET status = 'running', attempts = 1 WHERE id = %s", (job,))
        c.commit()
    return d, job


def _service(url, commands):
    uow = lambda: PostgresUnitOfWork(lambda: psycopg.connect(url), REPOSITORY_FACTORIES)  # noqa: E731
    runner = ClaudeCliRunner(commands, {"CLAUDE_CODE_OAUTH_TOKEN": TOKEN, "PATH": "/usr/bin", "HOME": "/tmp"},
                             lambda: ClaudeOptions("sonnet", "schema"), clock=lambda: datetime.now(UTC))
    return AnalyzeDocument(uow, runner, clock=lambda: datetime.now(UTC))


def test_assumed_schema_output_is_parsed_validated_and_stored(own_db_url):
    d, job = _setup(own_db_url)
    commands = ReplayCommands("assumed_schema_success.json")
    assert _service(own_db_url, commands).run(job, {"document_id": d}) == "done"
    assert "--json-schema" in commands.argv
    with psycopg.connect(own_db_url) as c:
        title, status, cat = c.execute(
            "SELECT d.title, d.status, c.name FROM documents d JOIN categories c ON c.id = d.category_id"
            " WHERE d.id = %s", (d,)).fetchone()
        usage = c.execute("SELECT input_tokens, output_tokens, model, estimated FROM ai_usage WHERE job_id = %s",
                          (job,)).fetchone()
    assert (title, status, cat) == ("브랜드 리뉴얼 사례 모음", "done", "브랜드")
    assert usage == (1500, 210, "claude-sonnet-assumed", False)


def test_quota_output_defers_job_and_stores_redacted_error(own_db_url):
    d, job = _setup(own_db_url)
    body = json.dumps({"is_error": True, "result": f"Claude AI usage limit reached|4102444800 {TOKEN}"})
    commands = ReplayCommands("assumed_quota_error.json", returncode=1)
    commands.stdout = body
    assert _service(own_db_url, commands).run(job, {"document_id": d}) == "deferred"
    with psycopg.connect(own_db_url) as c:
        status, attempts, err, run_after = c.execute(
            "SELECT status, attempts, last_error, run_after FROM jobs WHERE id = %s", (job,)).fetchone()
        doc = c.execute("SELECT status, status_detail FROM documents WHERE id = %s", (d,)).fetchone()
        c.execute("DELETE FROM app_settings WHERE key IN ('ai_paused_until', 'ai.pause_reason')")
        c.commit()
    assert status == "waiting_quota" and attempts == 0 and TOKEN not in err and "[REDACTED]" in err
    assert run_after.year == 2100 and doc == ("waiting_ai", "ai.quota")
