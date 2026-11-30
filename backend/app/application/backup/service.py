"""백업 요청·실행·복원 (FR73, 설계 §10.4). 소유자만 쓴다."""
from collections.abc import Callable

from app.application.audit.writer import SYSTEM_ACTOR, Actor, record
from app.application.documents.views import iso
from app.application.ports.backup import KIND_BACKUP, BackupArchiver, RestoreResult
from app.application.ports.jobs import Job
from app.domain.permissions import can


def is_owner(actor: Actor) -> bool:
    """계정 기능이 들어오기 전에는 역할이 없고 모든 요청이 소유자다. 역할이 생기면 `owner` 인 사람만 통과한다."""
    role = getattr(actor, "role", None)
    return role is None or can(role, "accounts.manage")


class BackupService:
    def __init__(self, uow_factory: Callable, archiver: BackupArchiver) -> None:
        self._uow = uow_factory
        self._archiver = archiver

    def request(self, actor: Actor) -> int:
        with self._uow() as uow:
            job_id = uow.jobs.enqueue(KIND_BACKUP, "ingest", {}, requested_by=actor.account_id)
            record(uow, actor, "backup.requested", None, {"job_id": job_id})
        return job_id

    def list(self) -> dict:
        return {"items": [{"name": b.name, "size_bytes": b.size_bytes, "created_at": iso(b.created_at)}
                          for b in self._archiver.list()]}

    def handle_backup(self, job: Job) -> None:
        info = self._archiver.create()
        with self._uow() as uow:
            record(uow, SYSTEM_ACTOR, "backup.created", None, {"name": info.name, "size_bytes": info.size_bytes})

    def restore(self, archive: str) -> RestoreResult:
        """복원한 뒤 되살아난 데이터베이스에 복원 기록을 남긴다."""
        result = self._archiver.restore(archive)
        with self._uow() as uow:
            record(uow, SYSTEM_ACTOR, "backup.restored", None,
                   {"name": result.name, "original_files": result.original_files})
        return result
