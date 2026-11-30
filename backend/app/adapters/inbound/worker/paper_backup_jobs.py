"""논문 가져오기(paper_fetch)와 백업(backup) 작업 처리기. 둘 다 변환 줄이다."""
from app.application.ports.backup import KIND_BACKUP
from app.application.ports.papers import KIND_PAPER_FETCH


def register(registry, container) -> None:
    if container is None:  # 조립 없이 만든 worker(단위 시험)
        return
    registry.handler(KIND_PAPER_FETCH, "ingest", container.get("paper_fetch_service").handle_paper_fetch)
    registry.handler(KIND_BACKUP, "ingest", container.get("backup_service").handle_backup)
