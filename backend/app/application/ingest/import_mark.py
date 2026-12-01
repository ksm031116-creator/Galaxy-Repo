"""가져온 이력(FR114): 올리기 폼 항목을 소유자 권한과 함께 확인한다. 자료 올리기와 새 버전 올리기가 함께 쓴다."""
from datetime import datetime

from app.application.audit.writer import Actor
from app.application.errors import AppError
from app.domain import permissions
from app.domain.change_marks import ImportMark, InvalidImportMark, parse_import_mark

ACTION = "documents.import_history"


def resolve_import_mark(actor: Actor, authored_at: str | None, note: str | None, analyze: str | None,
                        now: datetime) -> ImportMark | None:
    """셋 다 안 줬으면 None. 하나라도 주면 소유자만(403 auth.forbidden), 값이 틀리면 400 request.invalid."""
    if not any(v is not None and v.strip() for v in (authored_at, note, analyze)):
        return None
    if not permissions.can(actor.role, ACTION):
        raise AppError("auth.forbidden")
    try:
        return parse_import_mark(authored_at, note, analyze, now)
    except InvalidImportMark as exc:
        raise AppError("request.invalid", {"field": exc.field}) from None


def convert_payload(doc_id: int, mark: ImportMark | None) -> dict:
    """변환 작업의 payload. AI 정리를 건너뛸 때만 `analyze: false` 를 싣는다."""
    return {"document_id": doc_id, **({"analyze": False} if mark is not None and not mark.analyze else {})}


def audit_detail(mark: ImportMark | None) -> dict:
    """감사 기록 detail 에 더할 것. 기록의 시각은 그대로이고, 누가 무엇을 가져왔는지만 남긴다."""
    if mark is None:
        return {}
    out = {}
    if mark.authored_at is not None:
        out["authored_at"] = mark.authored_at.strftime("%Y-%m-%dT%H:%M:%SZ")
    if mark.note is not None:
        out["note"] = mark.note
    return out
