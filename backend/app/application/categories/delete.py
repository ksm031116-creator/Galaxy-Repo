"""카테고리 지우기(FR18): 소유자만, 그 카테고리와 아래 카테고리를 함께 지운다.

저장소 모양(uow.category_tree):
live_info(id) -> {id, name, is_uncategorized, path: [맨 위부터 이름]} | None  (지워졌거나 없으면 None)
descendants(id) -> [id, ...] (자기 자신 포함, 살아 있는 것만)
live_document_count(ids) -> int (휴지통에 없는 자료 수)
soft_delete(ids) -> None
"""
from collections.abc import Callable

from app.application.audit.writer import Actor, record
from app.application.errors import AppError
from app.domain import permissions
from app.domain.category_delete import category_delete_error


class CategoryDeleteService:
    def __init__(self, uow_factory: Callable) -> None:
        self._uow = uow_factory

    def delete(self, actor: Actor, category_id: int) -> None:
        if not permissions.can(actor.role, "categories.delete"):
            raise AppError("auth.forbidden")
        with self._uow() as uow:
            tree = uow.category_tree
            info = tree.live_info(category_id)
            if info is None:
                raise AppError("category.not_found")
            ids = tree.descendants(category_id)
            count = tree.live_document_count(ids)
            error = category_delete_error(is_uncategorized=info["is_uncategorized"], live_document_count=count)
            if error:
                raise AppError(error, {"document_count": count} if error == "category.not_empty" else None)
            tree.soft_delete(ids)
            record(uow, actor, "category.deleted", {"id": info["id"], "title": info["name"]},
                   {"path": info["path"], "descendant_count": len(ids) - 1}, target_type="category")
