"""올리기·변환·색인·자료 API 조립. 진짜/가짜 도구를 여기서 고른다.

내놓는 이름(container.get): embedder, blob_store, converter, web_fetcher, article_extractor, job_queue,
current_actor, intake_service, document_service, ingest_pipeline, purge_service,
category_queries, galaxy_queries, status_queries.
환경변수 GA_EMBEDDER=fake 이면 가짜 Embedder(시험용), WORKER_NAME 은 작업 표의 locked_by 이름.
"""
import os

from app.adapters.outbound.converters.subprocess_converter import SubprocessConverter
from app.adapters.outbound.embedding.fake import FakeEmbedder
from app.adapters.outbound.embedding.fastembed_embedder import FastEmbedEmbedder
from app.adapters.outbound.files.blob_store import FileBlobStore
from app.adapters.outbound.postgres.actors import OwnerActorProvider
from app.adapters.outbound.postgres.jobs import PgJobQueue
from app.adapters.outbound.system.process import SubprocessRunner
from app.adapters.outbound.web_fetch.extractor import TrafilaturaExtractor
from app.adapters.outbound.web_fetch.fetcher import SafeWebFetcher
from app.application.categories.read import CategoryQueries
from app.application.documents.purge import PurgeService
from app.application.objects.guarded_blobs import ReferenceGuardedBlobs
from app.application.documents.service import DocumentService
from app.application.documents.status import StatusQueries
from app.application.galaxy.read import GalaxyQueries
from app.application.ingest.indexing import Indexer
from app.application.ingest.intake import IntakeService
from app.application.ingest.pipeline import IngestPipeline


def wire(container) -> None:
    s = container.settings
    embedder = FakeEmbedder() if os.environ.get("GA_EMBEDDER") == "fake" else FastEmbedEmbedder(s.models_dir)
    blobs = ReferenceGuardedBlobs(FileBlobStore(s.originals_dir), container.uow)
    converter = SubprocessConverter(SubprocessRunner())
    fetcher = SafeWebFetcher()
    extractor = TrafilaturaExtractor()
    uow = container.uow
    container.provide("embedder", embedder)
    container.provide("blob_store", blobs)
    container.provide("converter", converter)
    container.provide("web_fetcher", fetcher)
    container.provide("article_extractor", extractor)
    container.provide("job_queue", PgJobQueue(container.connect, os.environ.get("WORKER_NAME", "worker")))
    container.provide("current_actor", OwnerActorProvider(container.connect))
    container.provide("intake_service", IntakeService(uow, blobs))
    container.provide("document_service", DocumentService(uow, blobs))
    container.provide("purge_service", PurgeService(uow, blobs))
    container.provide("category_queries", CategoryQueries(uow))
    container.provide("galaxy_queries", GalaxyQueries(uow))
    container.provide("status_queries", StatusQueries(uow))
    container.provide(
        "ingest_pipeline",
        IngestPipeline(uow, blobs, converter, Indexer(uow, embedder), fetcher, extractor,
                       ai_available=s.claude_token_present),
    )
