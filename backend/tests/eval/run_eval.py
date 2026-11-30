"""FR20 채점 스크립트 (설계 §8.5). 합성 자료 100건 이상을 시험용 데이터베이스에 넣고 hit@5를 센다.

실행: GA_LANE=ai scripts/test.sh fr20
  - 시험용 데이터베이스를 새로 만들고 끝나면 지운다(TEST_ADMIN_DATABASE_URL 필요).
  - 넣는 방법은 서비스와 같은 domain 조각내기·두 글자 묶음 코드다(AI 정리 없음: 메타 조각은 파일 이름뿐).
  - 환경변수 GA_EVAL_MODELS_DIR 에 fastembed 모델 폴더를 주면 진짜 모델로 조각 숫자를 만들고
    "키워드만", "뜻만", "합친 것(기준값별)"을 따로 잰다. 없으면 키워드만 잰다.
결과는 Markdown 표로 출력한다. tests/eval/RESULTS.md 에 붙여 남긴다.
통과 판정(종료 코드)은 키워드만 결과와, 모델이 있으면 서비스 기본 기준값의 합친 결과 둘 다로 한다.
"""
import os
import sys
import uuid

import psycopg
from psycopg import sql

from app.adapters.outbound.postgres.migrate import upgrade_to_head
from app.adapters.outbound.postgres.search_index import PgSearchIndex
from app.application.search.search_documents import DEFAULT_MIN_SIMILARITY, SearchDocuments
from tests.eval.corpus import DOCUMENTS, NOISE_QUERIES, PARAPHRASES, QUESTIONS, SHORT_QUERIES
from tests.eval.seed import insert_document

TOP = 5
PASS_QUESTIONS = 16
THRESHOLDS = (0.3, 0.4, 0.5)


class _Uow:
    def __init__(self, conn):
        self.search_index = PgSearchIndex(conn)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _SemanticOnly:
    """키워드 후보를 비워 뜻 검색만 재는 감싸개."""

    def __init__(self, conn):
        self.search_index = PgSearchIndex(conn)
        self.search_index.keyword_candidates = lambda *a, **k: []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def seed(conn, embedder=None) -> dict[str, int]:
    keys = {}
    for key, file_name, body in DOCUMENTS:
        doc_id, _ = insert_document(conn, file_name.rsplit(".", 1)[0], body, original_name=file_name,
                                    ai_title=False, status="analyzing", embedder=embedder)
        keys[key] = doc_id
    return keys


def _rank_rows(svc, names, items, top_only=True):
    rows, hits = [], 0
    for query, expected in items:
        found = [names[r.document["id"]] for r in svc.search(query, limit=20).results]
        rank = found.index(expected) + 1 if expected in found else None
        ok = rank is not None and (rank <= TOP if top_only else True)
        hits += ok
        rows.append((query, expected, rank, ok, found[:3]))
    return rows, hits


# 뜻 검색 규칙을 모두 끈 값(= 규칙을 더하기 전의 동작, 또는 "뜻만" 재기)
NO_EXTRA_RULES = dict(semantic_only_min=0.0, semantic_margin=9.0, min_semantic_chars=0, no_semantic_max_query_chars=0)


def evaluate(conn, keys, embedder=None, min_similarity=DEFAULT_MIN_SIMILARITY, uow=_Uow, **tuning) -> dict:
    names = {v: k for k, v in keys.items()}
    svc = SearchDocuments(lambda: uow(conn), lambda: embedder, min_similarity=min_similarity, **tuning)
    rows, hits = _rank_rows(svc, names, QUESTIONS)
    short_rows, short_hits = _rank_rows(svc, names, SHORT_QUERIES, top_only=False)
    para_rows, para_hits = _rank_rows(svc, names, PARAPHRASES)
    noise_rows = []
    for query in NOISE_QUERIES:
        found = [names[r.document["id"]] for r in svc.search(query, limit=20).results]
        noise_rows.append((query, len(found), found[:3]))
    return {"documents": len(keys), "rows": rows, "hits": hits, "short_rows": short_rows, "short_hits": short_hits,
            "para_rows": para_rows, "para_hits": para_hits, "noise_rows": noise_rows,
            "noise_results": sum(n for _, n, _ in noise_rows)}


def to_markdown(result: dict, mode: str) -> str:
    lines = [
        f"## {mode}",
        "",
        f"- 자료 {result['documents']}건, 질문 {len(result['rows'])}개",
        f"- **hit@{TOP}: {result['hits']} / {len(result['rows'])}** (통과 기준 {PASS_QUESTIONS})",
        f"- **짧은 검색어: {result['short_hits']} / {len(result['short_rows'])}** 결과에 나옴",
        f"- 참고(점수 밖) 바꿔 말한 질문: {result['para_hits']} / {len(result['para_rows'])} 위 {TOP} 안",
        f"- **관계없는 검색어 {len(result['noise_rows'])}개에 붙은 결과: {result['noise_results']}건** (적을수록 좋다)",
        "",
        "| 질문 | 정답 | 등수 | 위 5 | 위 3개 결과 |",
        "|---|---|---|---|---|",
    ]
    for q, exp, rank, ok, top3 in result["rows"]:
        lines.append(f"| {q} | {exp} | {rank or '-'} | {'O' if ok else 'X'} | {', '.join(top3)} |")
    lines += ["", "| 짧은 검색어 | 정답 | 등수 | 위 3개 결과 |", "|---|---|---|---|"]
    for q, exp, rank, _ok, top3 in result["short_rows"]:
        lines.append(f"| {q} | {exp} | {rank or '-'} | {', '.join(top3)} |")
    lines += ["", "| 참고: 바꿔 말한 질문 | 정답 | 등수 | 위 5 | 위 3개 결과 |", "|---|---|---|---|---|"]
    for q, exp, rank, ok, top3 in result["para_rows"]:
        lines.append(f"| {q} | {exp} | {rank or '-'} | {'O' if ok else 'X'} | {', '.join(top3)} |")
    lines += ["", "| 관계없는 검색어 | 결과 수 | 위 3개 |", "|---|---|---|"]
    for q, n, top3 in result["noise_rows"]:
        lines.append(f"| {q} | {n} | {', '.join(top3)} |")
    return "\n".join(lines)


def _passes(result) -> bool:
    return result["hits"] >= PASS_QUESTIONS and result["short_hits"] == len(SHORT_QUERIES)


def main() -> int:
    admin = os.environ["TEST_ADMIN_DATABASE_URL"]
    models_dir = os.environ.get("GA_EVAL_MODELS_DIR")
    embedder = None
    if models_dir:
        from app.adapters.outbound.embedding.fastembed_embedder import FastEmbedEmbedder

        embedder = FastEmbedEmbedder(models_dir)
    name = "eval_" + uuid.uuid4().hex[:12]
    with psycopg.connect(admin, autocommit=True) as c:
        c.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    url = admin.rsplit("/", 1)[0] + "/" + name
    try:
        upgrade_to_head(url)
        with psycopg.connect(url) as conn:
            keys = seed(conn, embedder)
            keyword = evaluate(conn, keys)
            print(to_markdown(keyword, "키워드만"))
            ok = _passes(keyword)
            if embedder is not None:
                semantic = evaluate(conn, keys, embedder, min_similarity=0.0, uow=_SemanticOnly, **NO_EXTRA_RULES)
                print("\n" + to_markdown(semantic, f"뜻만 ({embedder.model_name}, 기준값 없음)"))
                for t in THRESHOLDS:  # 추가 규칙 없이 기준값만 바꾼 것(이전 동작)
                    hybrid = evaluate(conn, keys, embedder, min_similarity=t, **NO_EXTRA_RULES)
                    print("\n" + to_markdown(hybrid, f"합친 것, 추가 규칙 없음 (기준값 {t})"))
                final = evaluate(conn, keys, embedder)  # 서비스 기본값(추가 규칙 포함)
                print("\n" + to_markdown(final, f"합친 것, 서비스 기본값 (기준값 {DEFAULT_MIN_SIMILARITY} + 추가 규칙)"))
                ok = ok and _passes(final)
                print("\n\n## 추가 규칙 값을 바꿔 본 것\n")
                print("| 바꾼 값 | hit@5 | 짧은 검색어 | 바꿔 말한 질문 | 관계없는 결과 |\n|---|---|---|---|---|")
                variants = [
                    ("뜻만 단독 기준값 0.45", dict(semantic_only_min=0.45)), ("뜻만 단독 기준값 0.55", dict(semantic_only_min=0.55)),
                    ("1등과의 차이 0.08", dict(semantic_margin=0.08)), ("1등과의 차이 0.16", dict(semantic_margin=0.16)),
                    ("짧은 조각 거르기 끔", dict(min_semantic_chars=0)),
                    ("두 글자 이하도 뜻 검색", dict(no_semantic_max_query_chars=0)),
                ]
                for label, tune in variants:
                    r = evaluate(conn, keys, embedder, **tune)
                    print(f"| {label} | {r['hits']}/{len(r['rows'])} | {r['short_hits']}/{len(r['short_rows'])} | "
                          f"{r['para_hits']}/{len(r['para_rows'])} | {r['noise_results']} |")
            conn.rollback()
        return 0 if ok else 1
    finally:
        with psycopg.connect(admin, autocommit=True) as c:
            c.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))


if __name__ == "__main__":
    sys.exit(main())
