"""요청 검사의 HTTP 어댑터. 판단은 domain.request_guard 가 하고 여기는 헤더를 읽어 넘길 뿐이다."""
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.domain.request_guard import GuardPolicy, RequestFacts, decide


def make_guard_middleware(policy: GuardPolicy):
    async def guard(request: Request, call_next):
        facts = RequestFacts(
            method=request.method,
            host=request.headers.get("host"),
            origin=request.headers.get("origin"),
            requested_with=request.headers.get("x-requested-with"),
        )
        decision = decide(facts, policy)
        if not decision.allowed:
            return JSONResponse({"error": {"code": decision.code, "detail": {}}}, status_code=403)
        return await call_next(request)

    return guard
