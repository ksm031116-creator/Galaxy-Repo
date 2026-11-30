"""카테고리 목록(읽기). 나무는 화면이 만든다."""
from collections.abc import Callable


class CategoryQueries:
    def __init__(self, uow_factory: Callable) -> None:
        self._uow = uow_factory

    def list(self) -> dict:
        with self._uow() as uow:
            rows = uow.categories_read.list_with_counts()
        return {"items": [
            {
                "id": r["id"], "parent_id": r["parent_id"], "name": r["name"], "description": r["description"],
                "depth": r["depth"], "color_index": r["color_index"] or 0, "document_count": r["document_count"],
                "is_new": r["is_new"], "is_uncategorized": r["is_uncategorized"],
            } for r in rows]}
