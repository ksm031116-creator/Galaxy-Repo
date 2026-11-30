"""검색과 AI 답변 주소 (docs/API_CONTRACT.md "검색과 AI 답변").

GET /api/search, POST /api/answers, GET /api/jobs/{id}. 오류는 문장 대신 코드로 준다.
결정 사항: limit은 1~50으로 자른다(기본 20). q가 비었거나 500자를 넘거나 kind가 약속에 없으면 400 search.invalid.
자료 정보는 자료 목록과 같은 application/documents/views.summary_view로 만든다.
"""
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from app.application.ports.search_index import SearchFilters
from app.application.search.answers import AiUnavailable, InvalidQuestion, MemberAiDisabled, MemberQuotaExceeded

KINDS = ("file", "url", "memo", "paper")
DEFAULT_LIMIT = 20
MAX_LIMIT = 50
MAX_QUERY_LEN = 500


def error(status: int, code: str, detail: dict | None = None) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "detail": detail or {}}}, status_code=status)


def _int(value: str | None) -> int | None:
    if value is None or value == "":
        return None
    return int(value)  # ValueError는 부르는 쪽이 400으로 바꾼다


def build_router(container) -> APIRouter:
    router = APIRouter()
    actor_of = container.get("current_actor")

    @router.get("/api/search")
    def search(request: Request):
        params = request.query_params
        q = (params.get("q") or "").strip()
        kind = params.get("kind") or None
        try:
            limit = _int(params.get("limit"))
            category_id = _int(params.get("category_id"))
        except ValueError:
            return error(400, "search.invalid")
        if not q or len(q) > MAX_QUERY_LEN or (kind is not None and kind not in KINDS):
            return error(400, "search.invalid")
        limit = DEFAULT_LIMIT if limit is None else max(1, min(MAX_LIMIT, limit))
        outcome = container.get("search.documents").search(q, limit=limit,
                                                            filters=SearchFilters(category_id=category_id, kind=kind))
        return {
            "query": outcome.query,
            "semantic_available": outcome.semantic_available,
            "results": [
                {"document": h.document, "score": h.score, "excerpt": h.excerpt,
                 "excerpt_from": h.excerpt_from, "heading_path": h.heading_path}
                for h in outcome.results
            ],
        }

    @router.post("/api/answers")
    async def request_answer(request: Request):
        try:
            body = await request.json()
        except ValueError:
            return error(400, InvalidQuestion.code)
        question = body.get("question") if isinstance(body, dict) else None
        try:
            job_id = await run_in_threadpool(container.get("search.request_answer").run, question, actor_of())
        except InvalidQuestion:
            return error(400, InvalidQuestion.code)
        except AiUnavailable:
            return error(503, AiUnavailable.code)
        except MemberQuotaExceeded:
            return error(429, MemberQuotaExceeded.code)
        except MemberAiDisabled:
            return error(403, MemberAiDisabled.code)
        return JSONResponse({"job_id": job_id}, status_code=202)

    @router.get("/api/jobs/{job_id}")
    def get_job(job_id: str):
        if not job_id.isdigit():
            return error(404, "job.not_found")
        job = container.get("search.get_job").run(int(job_id))
        if job is None:
            return error(404, "job.not_found")
        return job

    return router
