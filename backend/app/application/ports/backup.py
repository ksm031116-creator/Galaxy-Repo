"""백업·복원 포트 (FR73). 진짜 구현은 adapters/outbound/backup (pg_dump + 원본 폴더)."""
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

KIND_BACKUP = "backup"


@dataclass(frozen=True)
class BackupInfo:
    name: str
    size_bytes: int
    created_at: datetime


@dataclass(frozen=True)
class RestoreResult:
    name: str
    original_files: int


class BackupArchiver(Protocol):
    def create(self) -> BackupInfo:
        """데이터베이스 내보내기 + 원본 파일을 한 묶음으로 만든다. 실패하면 AppError(backup.*)."""

    def list(self) -> list[BackupInfo]:
        """최근 것부터."""

    def restore(self, archive: str) -> RestoreResult:
        """묶음 이름 또는 파일 경로. 데이터베이스와 원본을 모두 되돌린다. 실패하면 AppError(backup.*), 이때는 아무것도 바뀌지 않는다."""
