"""전체 구조 화면 자료(읽기). 자리를 못 받은 자료는 "처리 중" 자리에 임시로 놓는다(설계 §9.1-4)."""
from collections.abc import Callable

from app.application.documents.views import iso
from app.domain.galaxy_layout import pending_position


class GalaxyQueries:
    def __init__(self, uow_factory: Callable) -> None:
        self._uow = uow_factory

    def get(self) -> dict:
        with self._uow() as uow:
            cats = uow.categories_read.list_with_counts()
            stars = uow.categories_read.star_rows()
        versions = [s["layout_version"] for s in stars if s["layout_version"] is not None]
        return {
            "layout_version": max(versions) if versions else 1,
            "categories": [
                {
                    "id": c["id"], "parent_id": c["parent_id"], "name": c["name"], "color_index": c["color_index"] or 0,
                    "center": [c["center_x"] or 0.0, c["center_y"] or 0.0, c["center_z"] or 0.0],
                    "document_count": c["document_count"],
                } for c in cats],
            "stars": [self._star(s) for s in stars],
        }

    @staticmethod
    def _star(s: dict) -> dict:
        pending = s["x"] is None
        pos = pending_position(s["document_id"]) if pending else (s["x"], s["y"], s["z"])
        return {
            "document_id": s["document_id"], "title": s["title"], "category_id": s["category_id"],
            "position": [float(v) for v in pos], "pending": pending, "status": s["status"],
            "created_at": iso(s["created_at"]),
        }
