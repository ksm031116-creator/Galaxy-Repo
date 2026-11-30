"""변경 로그 저장소: 더하기만 한다(고치기·지우기는 트리거가 막는다)."""
import json


class PgAuditRepository:
    def __init__(self, conn) -> None:
        self._c = conn

    def append(self, *, actor_kind, actor_account_id, actor_login_id, on_behalf_of, action, target_type, target_id,
               target_title, detail, change_set_id=None) -> None:
        self._c.execute(
            "INSERT INTO audit_log (actor_kind, actor_account_id, actor_login_id, on_behalf_of, action, target_type, "
            "target_id, target_title, detail, change_set_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s)",
            (actor_kind, actor_account_id, actor_login_id, on_behalf_of, action, target_type, target_id, target_title,
             json.dumps(detail, ensure_ascii=False) if detail is not None else None, change_set_id))
