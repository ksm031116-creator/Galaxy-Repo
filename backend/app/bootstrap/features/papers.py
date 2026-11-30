"""버전·논문·관련 자료·백업 조립 (FR71, FR80~82, FR33, FR73). ingest 조립 뒤에 실행된다.

내놓는 이름(container.get): version_service, related_service, paper_intake, paper_fetch_service, backup_service.
BACKUPS_DIR(기본 /data/backups)는 백업 묶음을 두는 곳이다.
"""
import os

from app.adapters.outbound.backup.archiver import PgArchiver
from app.adapters.outbound.papers.catalog import ARXIV_INTERVAL_SECONDS, HttpPaperCatalog, HttpPdfDownloader, Throttle
from app.adapters.outbound.system.process import SubprocessRunner
from app.application.backup.service import BackupService
from app.application.documents.change_sets import ChangeSetService
from app.application.documents.related import RelatedService
from app.application.documents.versions import VersionService
from app.application.ingest.indexing import Indexer
from app.application.papers.service import PaperFetchService, PaperIntake


def wire(container) -> None:
    s = container.settings
    uow = container.uow
    embedder = container.get("embedder")
    fetcher = container.get("web_fetcher")
    throttle = Throttle(ARXIV_INTERVAL_SECONDS)
    archiver = PgArchiver(s.database_url, s.originals_dir, os.environ.get("BACKUPS_DIR", "/data/backups"),
                          SubprocessRunner())
    container.provide("version_service", VersionService(uow))
    container.provide("change_set_service", ChangeSetService(uow))
    container.provide("related_service", RelatedService(uow, lambda: embedder.model_name))
    container.provide("paper_intake", PaperIntake(uow))
    container.provide("paper_fetch_service", PaperFetchService(
        uow, container.get("blob_store"), HttpPaperCatalog(fetcher, throttle), HttpPdfDownloader(fetcher, throttle),
        fetcher, Indexer(uow, embedder), ai_available=s.claude_token_present))
    container.provide("backup_service", BackupService(uow, archiver))
