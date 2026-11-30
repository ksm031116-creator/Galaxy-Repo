"""변경 로그 읽기 (FR60~FR63). 더하기만 있고 고치거나 지우는 길은 없다.

저장소 모양: uow.audit_read.list(actor_kind, login_id, action, document_id, before_id, limit) -> rows (id 내림차순)
"""
import base64
from collections.abc import Callable

from app.application.audit.writer import Actor
from app.application.documents.views import iso
from app.application.errors import AppError
from app.domain import permissions

DEFAULT_LIMIT = 50
MAX_LIMIT = 200
ACTOR_KINDS = ("user", "ai", "system")


def _decode(cursor: str | None) -> int | None:
    if not cursor:
        return None
    try:
        return int(base64.urlsafe_b64decode(cursor.encode()).decode().removeprefix("a:"))
    except Exception:
        raise AppError("cursor.invalid") from None


def entry_view(row: dict) -> dict:
    target = None
    if row["target_type"]:
        target = {"type": row["target_type"], "id": row["target_id"], "title": row["target_title"]}
    actor = {"kind": row["actor_kind"], "login_id": row["actor_login_id"]}
    if row["on_behalf_of"]:
        actor["on_behalf_of"] = row["on_behalf_of"]
    return {"id": row["id"], "at": iso(row["at"]), "actor": actor, "action": row["action"], "target": target,
            "detail": row["detail"] or {}}


class AuditQueries:
    def __init__(self, uow_factory: Callable) -> None:
        self._uow = uow_factory

    def list(self, actor: Actor, actor_kind=None, login_id=None, action=None, document_id=None,
             limit: int | None = None, cursor: str | None = None) -> dict:
        if not permissions.can(actor.role, "audit.read"):
            raise AppError("auth.forbidden")
        if actor_kind and actor_kind not in ACTOR_KINDS:
            raise AppError("audit.invalid", {"field": "actor"})
        limit = min(max(limit or DEFAULT_LIMIT, 1), MAX_LIMIT)
        before = _decode(cursor)
        with self._uow() as uow:
            rows = uow.audit_read.list(actor_kind=actor_kind or None, login_id=login_id or None,
                                       action=action or None, document_id=document_id, before_id=before,
                                       limit=limit + 1)
        page = rows[:limit]
        nxt = base64.urlsafe_b64encode(f"a:{page[-1]['id']}".encode()).decode() if len(rows) > limit else None
        return {"items": [entry_view(r) for r in page], "next_cursor": nxt}
