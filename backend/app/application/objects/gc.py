"""안 쓰는 객체와 원본 파일 정리 (FR108).

- 객체: 참조 수를 실제 버전 스냅샷에서 다시 센 뒤, 참조가 0이고 다른 객체의 차이 기준이 아닌 것을 지운다.
  기준이 되는 객체는 **지우지 않고 남긴다**(그 위의 차이를 풀어 다시 쓰는 대신). 끝 쪽부터 지우므로 사슬 전체가 쓸려 나간다.
- 변경 줄 수(`diff_stats`): 객체에도 지금 본문에도 없는 지문의 행을 지운다.
- 원본 파일: 자료(휴지통 포함)나 어떤 변경의 스냅샷도 가리키지 않는 파일. 막 올라온 파일을 지우지 않게 grace 초보다
  오래된 것만 지운다.
"""
import logging
import time
from collections.abc import Callable

from app.application.ports.ingest import BlobStore
from app.application.ports.jobs import Job
from app.application.ports.objects import BlobInventory
from app.domain.commits import EMPTY_HASH

log = logging.getLogger("gc")
ORIGINAL_GRACE_SECONDS = 3600


class GcService:
    def __init__(self, uow_factory: Callable, blobs: BlobStore, inventory: BlobInventory,
                 clock: Callable[[], float] = time.time, grace_seconds: float = ORIGINAL_GRACE_SECONDS) -> None:
        self._uow = uow_factory
        self._blobs = blobs
        self._inventory = inventory
        self._clock = clock
        self._grace = grace_seconds

    def run(self) -> dict:
        removed_objects = 0
        with self._uow() as uow:
            uow.objects.lock_for_gc()
            uow.objects.recount_refs()
            while True:
                n = uow.objects.delete_unreferenced_once()
                if n == 0:
                    break
                removed_objects += n
            stats_removed = uow.diff_stats.delete_orphans(EMPTY_HASH)  # 더 이상 없는 본문 지문의 줄 수
            referenced = uow.revisions.referenced_originals()
        removed_files = 0
        now = self._clock()
        for sha, modified in self._inventory.list_blobs():
            if sha in referenced or now - modified < self._grace:
                continue
            try:
                self._blobs.delete(sha)
                removed_files += 1
            except OSError:
                log.exception("could not delete original %s", sha)
        if stats_removed:
            log.info("gc_objects: removed %s line-count rows", stats_removed)
        return {"objects_removed": removed_objects, "originals_removed": removed_files}

    def handle(self, job: Job) -> None:
        log.info("gc_objects: %s", self.run())
