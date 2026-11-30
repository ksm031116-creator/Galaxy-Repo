"""두 작업 줄을 합칠 때 찾은 문제의 재현 시험."""
import psycopg

from app.adapters.outbound.postgres.ai_jobs import PgAiJobStore
from app.adapters.outbound.postgres.jobs import PgJobQueue


def test_completing_a_job_keeps_the_result_a_handler_stored(migrated_url):
    def connect():
        return psycopg.connect(migrated_url)

    with connect() as c:
        job_id = PgAiJobStore(c).enqueue("answer", "ai", {"question": "q"}, priority=100)
        c.commit()
    queue = PgJobQueue(connect, "merge-test")
    job = queue.claim_next("ai")
    assert job.id == job_id
    with connect() as c:  # 처리기(AnswerQuestion)가 답을 저장한다
        PgAiJobStore(c).set_result(job_id, {"found": False, "answer": "", "citations": []})
        c.commit()
    queue.complete(job)  # 줄 처리기는 result 없이 끝낸다
    with connect() as c:
        status, result = c.execute("SELECT status, result FROM jobs WHERE id = %s", (job_id,)).fetchone()
    assert status == "done" and result == {"found": False, "answer": "", "citations": []}
