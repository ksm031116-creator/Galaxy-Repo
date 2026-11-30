"""변경 로그 쓰기(설계 §10.3). 일의 순서 안에서, 자료를 바꾸는 것과 같은 묶음으로 쓴다."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Actor:
    kind: str  # user | ai | system
    account_id: int | None
    login_id: str | None
    on_behalf_of: str | None = None
    role: str | None = None  # owner | member (로그인한 계정일 때)


SYSTEM_ACTOR = Actor(kind="system", account_id=None, login_id=None)


def record(uow, actor: Actor, action: str, doc: dict | None = None, detail: dict | None = None,
           target_type: str = "document") -> None:
    uow.audit.append(
        actor_kind=actor.kind,
        actor_account_id=actor.account_id,
        actor_login_id=actor.login_id,
        on_behalf_of=actor.on_behalf_of,
        action=action,
        target_type=target_type if doc else None,
        target_id=doc["id"] if doc else None,
        target_title=(doc.get("title") or doc.get("original_name")) if doc else None,
        detail=detail,
    )
