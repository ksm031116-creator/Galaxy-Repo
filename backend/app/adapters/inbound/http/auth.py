"""계정 API (API_CONTRACT "계정"): 세션, 최초 설정, 가입, 로그인, 승인."""
from fastapi import APIRouter, Body, Request, Response

from app.adapters.inbound.http.auth_gate import AccountRoute, clear_session_cookie, set_session_cookie
from app.application.accounts.context import MODE_ACCOUNTS


def build_router(container) -> APIRouter:
    router = APIRouter(route_class=AccountRoute)
    service = container.get("account_service")
    actor_of = container.get("current_actor")
    context = container.get("actor_context")

    announced: list[bool] = []

    def announce_setup_code() -> None:
        if announced:  # FastAPI 가 시작 처리를 두 번 부르는 경우가 있어, 코드는 한 번만 만든다
            return
        announced.append(True)
        code = service.announce_setup_code()
        if code:  # 코드가 로그에 나가는 유일한 줄이다(README: docker compose logs api)
            print(f"[SETUP] one-time setup code: {code}", flush=True)

    router.add_event_handler("startup", announce_setup_code)

    @router.get("/api/session")
    def get_session():
        actor = context.get() if service.mode == MODE_ACCOUNTS else actor_of()
        return service.session_view(actor)

    @router.post("/api/setup", status_code=204)
    def setup(request: Request, body: dict = Body(...)):
        result = service.complete_setup(str(body.get("setup_code") or ""), str(body.get("password") or ""))
        response = Response(status_code=204)
        set_session_cookie(response, request, result.token)
        return response

    @router.post("/api/auth/register", status_code=202)
    def register(body: dict = Body(...)):
        service.register(str(body.get("login_id") or ""), str(body.get("password") or ""))
        return Response(status_code=202)

    @router.post("/api/auth/login", status_code=204)
    def login(request: Request, body: dict = Body(...)):
        result = service.login(str(body.get("login_id") or ""), str(body.get("password") or ""))
        response = Response(status_code=204)
        set_session_cookie(response, request, result.token)
        return response

    @router.post("/api/auth/logout", status_code=204)
    def logout():
        service.logout(context.get())
        response = Response(status_code=204)
        clear_session_cookie(response)
        return response

    @router.get("/api/admin/accounts")
    def list_accounts():
        return service.list_accounts(actor_of())

    @router.post("/api/admin/accounts/{account_id}/approve", status_code=204)
    def approve(account_id: int):
        service.approve(actor_of(), account_id)
        return Response(status_code=204)

    @router.post("/api/admin/accounts/{account_id}/reject", status_code=204)
    def reject(account_id: int):
        service.reject(actor_of(), account_id)
        return Response(status_code=204)

    return router
