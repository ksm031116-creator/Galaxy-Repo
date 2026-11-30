"""FR20 채점 스크립트 (설계 §8.5). 합성 자료 100건 이상을 시험용 데이터베이스에 넣고 hit@5를 센다.

실행(키워드만): GA_LANE=ai scripts/test.sh eval
  - 시험용 데이터베이스를 새로 만들고 끝나면 지운다(TEST_ADMIN_DATABASE_URL 필요).
  - 넣는 방법은 서비스와 같은 domain 조각내기·두 글자 묶음 코드다(AI 정리 없음: 메타 조각은 파일 이름뿐).
  - 뜻 검색(모델)은 이 작업 줄에 없어서 "키워드만" 결과를 낸다. Embedder가 붙으면 `embedder=`로 넘긴다.
결과는 Markdown 표로 출력한다. tests/eval/RESULTS.md 에 붙여 남긴다.
"""
import os
import sys
import uuid

import psycopg
from psycopg import sql

from app.adapters.outbound.postgres.migrate import upgrade_to_head
from app.adapters.outbound.postgres.search_index import PgSearchIndex
from app.application.search.search_documents import SearchDocuments
from tests.eval.corpus import DOCUMENTS, PARAPHRASES, QUESTIONS, SHORT_QUERIES
from tests.eval.seed import insert_document

TOP = 5
PASS_QUESTIONS = 16


class _Uow:
    def __init__(self, conn):
        self.search_index = PgSearchIndex(conn)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def seed(conn) -> dict[str, int]:
    keys = {}
    for key, file_name, body in DOCUMENTS:
        doc_id, _ = insert_document(conn, file_name.rsplit(".", 1)[0], body, original_name=file_name,
                                    ai_title=False, status="analyzing")
        keys[key] = doc_id
    return keys


def evaluate(conn, embedder=None) -> dict:
    keys = seed(conn)
    names = {v: k for k, v in keys.items()}
    svc = SearchDocuments(lambda: _Uow(conn), lambda: embedder)
    rows, hits = [], 0
    for question, expected in QUESTIONS:
        found = [names[r.document["id"]] for r in svc.search(question, limit=20).results]
        rank = found.index(expected) + 1 if expected in found else None
        ok = rank is not None and rank <= TOP
        hits += ok
        rows.append((question, expected, rank, ok, found[:3]))
    short_rows, short_hits = [], 0
    for query, expected in SHORT_QUERIES:
        found = [names[r.document["id"]] for r in svc.search(query, limit=20).results]
        rank = found.index(expected) + 1 if expected in found else None
        short_hits += rank is not None
        short_rows.append((query, expected, rank, len(found)))
    para_rows, para_hits = [], 0
    for question, expected in PARAPHRASES:
        found = [names[r.document["id"]] for r in svc.search(question, limit=20).results]
        rank = found.index(expected) + 1 if expected in found else None
        ok = rank is not None and rank <= TOP
        para_hits += ok
        para_rows.append((question, expected, rank, ok, found[:3]))
    return {"documents": len(keys), "rows": rows, "hits": hits, "short_rows": short_rows, "short_hits": short_hits,
            "para_rows": para_rows, "para_hits": para_hits}


def to_markdown(result: dict, mode: str) -> str:
    lines = [
        f"## {mode}",
        "",
        f"- 자료 {result['documents']}건, 질문 {len(result['rows'])}개",
        f"- **hit@{TOP}: {result['hits']} / {len(result['rows'])}** (통과 기준 {PASS_QUESTIONS})",
        f"- **짧은 검색어: {result['short_hits']} / {len(result['short_rows'])}** 결과에 나옴",
        f"- 참고(점수 밖) 바꿔 말한 질문: {result['para_hits']} / {len(result['para_rows'])} 위 {TOP} 안",
        "",
        "| 질문 | 정답 | 등수 | 위 5 | 위 3개 결과 |",
        "|---|---|---|---|---|",
    ]
    for q, exp, rank, ok, top3 in result["rows"]:
        lines.append(f"| {q} | {exp} | {rank or '-'} | {'O' if ok else 'X'} | {', '.join(top3)} |")
    lines += ["", "| 짧은 검색어 | 정답 | 등수 | 결과 수 |", "|---|---|---|---|"]
    for q, exp, rank, n in result["short_rows"]:
        lines.append(f"| {q} | {exp} | {rank or '-'} | {n} |")
    lines += ["", "| 참고: 바꿔 말한 질문 | 정답 | 등수 | 위 5 | 위 3개 결과 |", "|---|---|---|---|---|"]
    for q, exp, rank, ok, top3 in result["para_rows"]:
        lines.append(f"| {q} | {exp} | {rank or '-'} | {'O' if ok else 'X'} | {', '.join(top3)} |")
    return "\n".join(lines)


def main() -> int:
    admin = os.environ["TEST_ADMIN_DATABASE_URL"]
    name = "eval_" + uuid.uuid4().hex[:12]
    with psycopg.connect(admin, autocommit=True) as c:
        c.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    url = admin.rsplit("/", 1)[0] + "/" + name
    try:
        upgrade_to_head(url)
        with psycopg.connect(url) as conn:
            result = evaluate(conn)
            conn.rollback()
        print(to_markdown(result, "키워드만 (뜻 검색 모델 없음)"))
        ok = result["hits"] >= PASS_QUESTIONS and result["short_hits"] == len(SHORT_QUERIES)
        return 0 if ok else 1
    finally:
        with psycopg.connect(admin, autocommit=True) as c:
            c.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))


if __name__ == "__main__":
    sys.exit(main())
