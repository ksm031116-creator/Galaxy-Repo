"""Yggdrasil Diff 조립 (FR100~FR108). ingest 조립 뒤에 실행된다.

내놓는 이름(container.get): yggdrasil_queries, revision_service, gc_service, diff_stats_filler.
"""
from app.application.documents.revisions import RevisionService
from app.application.objects.gc import GcService
from app.application.yggdrasil.line_stats import DiffStatsFiller
from app.application.yggdrasil.queries import YggdrasilQueries


def wire(container) -> None:
    uow = container.uow
    blobs = container.get("blob_store")
    container.provide("yggdrasil_queries", YggdrasilQueries(uow))
    container.provide("revision_service", RevisionService(uow, blobs))
    container.provide("gc_service", GcService(uow, blobs, blobs))
    container.provide("diff_stats_filler", DiffStatsFiller(uow))
