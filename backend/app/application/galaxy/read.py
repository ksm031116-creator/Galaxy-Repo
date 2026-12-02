"""전체 구조 화면 자료(읽기). 자리를 못 받은 자료는 "처리 중" 자리에 임시로 놓는다(설계 §9.1-4).

AI 정리 없이 끝난 자료(가져오기의 analyze=false, 상태 done)는 별 자리가 저장돼 있지 않다. 이런 자료는 "처리 중"이
아니므로, 읽을 때 자기 카테고리 묶음 안의 자리를 계산해 준다(자료 번호로 정해지는 고정 자리). "다시 배치"를 하면 저장된다.

카테고리마다 묶음 반지름(`radius`)과 아래까지 합친 자료 수(`total_document_count`)를 함께 준다(FR118).
"처리 중" 고리는 분류된 별 전체 묶음 바깥에 둔다.
"""
import math
from collections.abc import Callable

from app.application.documents.views import iso
from app.domain.document_status import DocumentStatus
from app.domain.galaxy_hierarchy import cluster_extents, star_spread
from app.domain.galaxy_layout import PENDING_RING_RADIUS, pending_position, star_position

PENDING_MARGIN = 80.0
PENDING_SCALE = 1.2


class GalaxyQueries:
    def __init__(self, uow_factory: Callable) -> None:
        self._uow = uow_factory

    def get(self) -> dict:
        with self._uow() as uow:
            cats = uow.categories_read.list_with_counts()
            stars = uow.categories_read.star_rows()
        versions = [s["layout_version"] for s in stars if s["layout_version"] is not None]
        centers = {c["id"]: (c["center_x"] or 0.0, c["center_y"] or 0.0, c["center_z"] or 0.0) for c in cats}
        by_id = {c["id"]: c for c in cats}
        for s in stars:  # 정리 없이 끝난 자료: 저장된 자리가 없어도 자기 카테고리 안에 놓는다
            cat = by_id.get(s["category_id"])
            if s["x"] is None and s["status"] == DocumentStatus.DONE.value and cat is not None:
                spread = star_spread(cat["document_count"], cat.get("depth") or 1)
                s["x"], s["y"], s["z"] = star_position(centers[cat["id"]], s["document_id"], None, spread)
        extents = cluster_extents(
            [(c["id"], c["parent_id"], centers[c["id"]], c.get("depth") or 1, c["document_count"]) for c in cats],
            [(s["category_id"], (s["x"], s["y"], s["z"])) for s in stars if s["x"] is not None])
        reach = max((math.hypot(centers[cid][0], centers[cid][2]) + extents[cid][0] for cid in centers), default=0.0)
        ring = max(PENDING_RING_RADIUS, reach * PENDING_SCALE + PENDING_MARGIN)
        return {
            "layout_version": max(versions) if versions else 1,
            "categories": [
                {
                    "id": c["id"], "parent_id": c["parent_id"], "name": c["name"], "color_index": c["color_index"] or 0,
                    "center": list(centers[c["id"]]),
                    "document_count": c["document_count"],
                    "total_document_count": extents[c["id"]][1],
                    "radius": math.ceil(extents[c["id"]][0] * 1000) / 1000,  # 올림: 감싸는 값이 줄지 않게
                } for c in cats],
            "stars": [self._star(s, ring) for s in stars],
        }

    @staticmethod
    def _star(s: dict, ring: float) -> dict:
        pending = s["x"] is None
        pos = pending_position(s["document_id"], ring) if pending else (s["x"], s["y"], s["z"])
        return {
            "document_id": s["document_id"], "title": s["title"], "category_id": s["category_id"],
            "position": [float(v) for v in pos], "pending": pending, "status": s["status"],
            "created_at": iso(s["created_at"]),
            # 타임랩스(FR119). 이 칸을 주지 않는 저장소(가짜 등)에서는 저장한 시각으로 둔다.
            "born_at": iso(s.get("born_at") or s["created_at"]),
        }
