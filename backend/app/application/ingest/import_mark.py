"""가져온 이력(FR114): 올리기 폼 항목을 소유자 권한과 함께 확인한다. 자료 올리기와 새 버전 올리기가 함께 쓴다."""
from dataclasses import dataclass
from datetime import datetime

from app.application.audit.writer import Actor, record
from app.application.categories.ensure_path import ensure_category_path
from app.application.errors import AppError
from app.domain import permissions
from app.domain.category_path import clamp_max_depth, resolve_path
from app.domain.category_root import InvalidCategoryRoot, parse_category_root, parse_import_title
from app.domain.change_marks import ImportMark, InvalidImportMark, parse_import_mark

ACTION = "documents.import_history"
MAX_DEPTH_KEY = "category_max_depth"  # app_settings. 없으면 4단계(FR12)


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


@dataclass(frozen=True)
class RootAndTitle:
    """올리기 항목 `category_root`, `title`(FR116, FR117). 값이 없으면 None."""
    root_path: tuple[str, ...] | None
    title: str | None


def resolve_root_and_title(actor: Actor, uow_factory, category_root: str | None, title: str | None) -> RootAndTitle:
    """둘 다 안 줬으면(빈 값 포함) 아무것도 안 본다. 하나라도 주면 소유자만(403), 값이 틀리면 400 request.invalid.

    틀린 것은 아무것도 저장하기 전에 거절한다. 읽기만 하며 카테고리는 만들지 않는다(만들기는 올리는 묶음 안에서 한다).
    """
    given_root = category_root is not None and category_root.strip() != ""
    given_title = title is not None and title.strip() != ""
    if not given_root and not given_title:
        return RootAndTitle(None, None)
    if not permissions.can(actor.role, ACTION):
        raise AppError("auth.forbidden")
    try:
        clean_title = parse_import_title(title) if given_title else None
        path = None
        if given_root:
            with uow_factory() as uow:
                store = uow.analysis_store
                max_depth = clamp_max_depth(store.get_setting(MAX_DEPTH_KEY))
                path = parse_category_root(category_root, max_depth)
                reject_uncategorized(store, path)
    except InvalidCategoryRoot as exc:
        raise AppError("request.invalid", {"field": exc.field}) from None
    return RootAndTitle(path, clean_title)


def reject_uncategorized(store, path: tuple[str, ...]) -> None:
    """경로가 "미분류" 자체이면 거절한다. 그 카테고리는 뿌리가 될 수 없다(읽기만 한다)."""
    categories = store.active_categories()
    uncategorized = next((c.id for c in categories if c.is_uncategorized), None)
    found = resolve_path(path, [(c.id, c.parent_id, c.name) for c in categories],
                         [uncategorized] if uncategorized is not None else [])
    if uncategorized is not None and not found.to_create and found.parent_id == uncategorized:
        raise InvalidCategoryRoot("category_root")


def create_root(uow, actor: Actor, path: tuple[str, ...], max_depth: int) -> int:
    """뿌리 경로의 카테고리를 만들거나 다시 쓰고 맨 아래 번호를 돌려준다. 만든 것마다 변경 로그를 남긴다."""
    store = uow.analysis_store
    uncategorized = next((c.id for c in store.active_categories() if c.is_uncategorized), None)
    leaf, created = ensure_category_path(store, path, uncategorized, max_depth)
    if leaf is None or leaf == uncategorized:
        raise AppError("request.invalid", {"field": "category_root"})
    for cid, name, _description, parent, depth in created:
        record(uow, actor, "category.created", {"id": cid, "title": name},
               {"parent_id": parent, "depth": depth, "reason": "category_root"}, target_type="category")
    return leaf
