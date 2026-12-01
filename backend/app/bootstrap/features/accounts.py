"""계정·변경 로그·휴지통 조립. `ingest` 뒤에 불러야 한다(그쪽의 `current_actor` 를 덮는다).

환경변수 GA_AUTH_MODE = single_owner(기본) | accounts (설계 §10.1).
내놓는 이름: auth_mode, actor_context, account_service, audit_queries, trash_service, category_delete_service, http_middlewares.
"""
import os

from app.adapters.inbound.http.auth_gate import ACTOR_CONTEXT, make_auth_gate
from app.adapters.outbound.security.tools import Argon2Hasher, RandomSessionTokens, RandomSetupCodes, SystemClock
from app.application.accounts.context import MODE_ACCOUNTS, RequestActorProvider, parse_mode
from app.application.accounts.service import AccountService
from app.application.audit.read import AuditQueries
from app.application.categories.delete import CategoryDeleteService
from app.application.trash.service import TrashService


def wire(container, environ=None, hasher=None, tokens=None, clock=None, code_source=None) -> None:
    mode = parse_mode((environ if environ is not None else os.environ).get("GA_AUTH_MODE"))
    uow = container.uow
    service = AccountService(uow, hasher or Argon2Hasher(), tokens or RandomSessionTokens(), clock or SystemClock(),
                             code_source or RandomSetupCodes(), mode)
    container.provide("auth_mode", mode)
    container.provide("actor_context", ACTOR_CONTEXT)
    container.provide("account_service", service)
    container.provide("audit_queries", AuditQueries(uow))
    container.provide("trash_service", TrashService(uow, container.get("blob_store")))
    container.provide("category_delete_service", CategoryDeleteService(uow))
    container.provide("http_middlewares", [make_auth_gate(service, ACTOR_CONTEXT)] if mode == MODE_ACCOUNTS else [])
    container.replace("current_actor", RequestActorProvider(mode, container.get("current_actor"), ACTOR_CONTEXT))
