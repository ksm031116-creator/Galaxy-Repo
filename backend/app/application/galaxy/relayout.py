""""다시 배치" (API 약속 POST /api/galaxy/relayout, 설계 §9.1-9).

api는 `relayout` 작업을 변환 줄(ingest)에 넣고 작업 번호를 돌려준다. 화면은 GET /api/jobs/{id}로 끝을 기다린다.
worker는 모든 카테고리 중심과 별 자리를 새 배치 번호(layout_version)로 한 묶음 안에서 다시 쓴다.
"""
from collections.abc import Callable, Mapping

from app.application.ports.analysis_store import AuditEntry
from app.domain.relayout import plan_categories, plan_stars

KIND_RELAYOUT = "relayout"


class RequestRelayout:
    def __init__(self, uow_factory: Callable[[], object]) -> None:
        self._uow_factory = uow_factory

    def run(self) -> int:
        with self._uow_factory() as uow:
            jobs = uow.ai_jobs
            return jobs.enqueue(KIND_RELAYOUT, "ingest", {}, requested_by=jobs.owner_account_id())


class RelayoutGalaxy:
    def __init__(self, uow_factory: Callable[[], object]) -> None:
        self._uow_factory = uow_factory

    def run(self, job_id: int, payload: Mapping | None = None) -> dict:
        with self._uow_factory() as uow:
            layout = uow.layout
            unc = layout.uncategorized_id()
            placed = plan_categories(layout.category_counts(), unc, layout.category_parents())
            positions = plan_stars(layout.placed_stars(), placed, unc)
            version = layout.next_layout_version()
            layout.apply(placed, positions, version)
            requested_by = uow.ai_jobs.owner_account_id()
            login = uow.analysis_store.account_login(requested_by)
            summary = {"layout_version": version, "categories": len(placed), "stars": len(positions)}
            uow.analysis_store.append_audit(AuditEntry(
                "user", requested_by, login, None, "galaxy.relayout", "galaxy", None, None,
                {**summary, "job_id": job_id}))
        return summary
