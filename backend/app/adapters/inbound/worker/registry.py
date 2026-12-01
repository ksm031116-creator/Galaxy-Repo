"""작업 처리기를 등록하는 모듈 목록. 기능을 더할 때 이 목록에 한 줄만 더한다.
각 모듈은 `register(registry, container)` 를 둔다. 예: from . import ingest_jobs
"""
from . import ai_jobs, ingest_jobs, layout_jobs, paper_backup_jobs, quota_jobs, yggdrasil_jobs

HANDLER_MODULES: list = [ingest_jobs, ai_jobs, layout_jobs, paper_backup_jobs, quota_jobs, yggdrasil_jobs]
