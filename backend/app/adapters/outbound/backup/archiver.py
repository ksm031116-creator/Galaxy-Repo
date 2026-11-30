"""백업 묶음(.tar.gz) 만들기와 되돌리기 (FR73).

묶음 안: db.pgdump(pg_dump 사용자 지정 형식) + manifest.json + originals/<앞 두 글자>/<지문>.
Claude 토큰, .env, 모델 파일, claude-home 은 읽지도 않는다. 복원은 데이터베이스를 한 묶음(트랜잭션)으로 되돌리므로
실패하면 아무것도 바뀌지 않는다. 원본 폴더는 데이터베이스가 성공한 뒤에 바꾼다.
"""
import io
import json
import os
import shutil
import tarfile
import uuid
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from psycopg.conninfo import conninfo_to_dict

from app.application.errors import AppError
from app.application.ports.backup import BackupInfo, RestoreResult
from app.domain.backup_rules import (
    DB_MEMBER, FORMAT_VERSION, MANIFEST_MEMBER, ORIGINALS_PREFIX, backup_name, is_allowed_member, is_backup_name,
    member_for_hash,
)

PG_TIMEOUT_SECONDS = 3600
_SHA_DIR_LEN = 2


def _pg_env(database_url: str) -> dict[str, str]:
    """비밀번호를 명령 줄에 두지 않고 환경변수로 넘긴다."""
    info = conninfo_to_dict(database_url)
    mapping = {"host": "PGHOST", "port": "PGPORT", "user": "PGUSER", "password": "PGPASSWORD", "dbname": "PGDATABASE"}
    env = {"PATH": os.environ.get("PATH", "")}
    env.update({var: str(info[key]) for key, var in mapping.items() if info.get(key)})
    return env


class PgArchiver:
    def __init__(self, database_url: str, originals_dir: str, backups_dir: str, runner,
                 clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc)) -> None:
        self._env = _pg_env(database_url)
        self._originals = Path(originals_dir)
        self._backups = Path(backups_dir)
        self._runner = runner
        self._clock = clock

    # --- 목록 ---
    def list(self) -> list[BackupInfo]:
        if not self._backups.is_dir():
            return []
        out = []
        for entry in self._backups.iterdir():
            if is_backup_name(entry.name) and entry.is_file():
                st = entry.stat()
                out.append(BackupInfo(entry.name, st.st_size, datetime.fromtimestamp(st.st_mtime, timezone.utc)))
        return sorted(out, key=lambda b: b.name, reverse=True)

    # --- 만들기 ---
    def create(self) -> BackupInfo:
        self._backups.mkdir(parents=True, exist_ok=True)
        work = self._backups / f".tmp-{uuid.uuid4().hex}"
        work.mkdir()
        try:
            dump = work / DB_MEMBER
            res = self._runner.run(["pg_dump", "--format=custom", "--no-owner", "--file", str(dump)],
                                   timeout=PG_TIMEOUT_SECONDS, env=self._env)
            if res.returncode != 0 or not dump.is_file():
                raise AppError("backup.dump_failed", {"stderr": res.stderr.decode("utf-8", "replace")[-500:]})
            files = sorted(self._original_files())
            now = self._clock()
            name = backup_name(now, {b.name for b in self.list()})
            manifest = {"format": FORMAT_VERSION, "created_at": now.isoformat(), "original_files": len(files)}
            tmp_archive = work / name
            with tarfile.open(tmp_archive, "w:gz") as tar:
                tar.add(dump, arcname=DB_MEMBER)
                data = json.dumps(manifest).encode()
                info = tarfile.TarInfo(MANIFEST_MEMBER)
                info.size, info.mtime = len(data), int(now.timestamp())
                tar.addfile(info, fileobj=io.BytesIO(data))
                for sha in files:
                    tar.add(self._originals / sha[:_SHA_DIR_LEN] / sha, arcname=member_for_hash(sha))
            final = self._backups / name
            os.replace(tmp_archive, final)  # 한 번에 바뀌므로 반쪽짜리 묶음이 목록에 보이지 않는다
            st = final.stat()
            return BackupInfo(name, st.st_size, datetime.fromtimestamp(st.st_mtime, timezone.utc))
        finally:
            shutil.rmtree(work, ignore_errors=True)

    def _original_files(self):
        if not self._originals.is_dir():
            return
        for sub in self._originals.iterdir():
            if sub.is_dir() and len(sub.name) == _SHA_DIR_LEN and not sub.name.startswith("."):
                for f in sub.iterdir():
                    if f.is_file() and f.name.startswith(sub.name) and is_allowed_member(member_for_hash(f.name)):
                        yield f.name

    # --- 되돌리기 ---
    def restore(self, archive: str) -> RestoreResult:
        path = Path(archive) if os.path.isfile(archive) else self._backups / Path(archive).name
        if not path.is_file():
            raise AppError("backup.not_found", {"archive": archive})
        stage = self._originals / f".restore-{uuid.uuid4().hex}"
        stage.mkdir(parents=True, exist_ok=True)
        try:
            count = self._unpack(path, stage)
            res = self._runner.run(
                ["pg_restore", "--clean", "--if-exists", "--single-transaction", "--no-owner", "--exit-on-error",
                 "--dbname", self._env.get("PGDATABASE", ""), str(stage / DB_MEMBER)],
                timeout=PG_TIMEOUT_SECONDS, env=self._env)
            if res.returncode != 0:
                raise AppError("backup.restore_failed", {"stderr": res.stderr.decode("utf-8", "replace")[-500:]})
            self._swap_originals(stage)
        finally:
            shutil.rmtree(stage, ignore_errors=True)
        return RestoreResult(path.name, count)

    @staticmethod
    def _unpack(archive: Path, stage: Path) -> int:
        """허용된 이름만 꺼낸다. 이름이 하나라도 이상하면 아무것도 꺼내지 않고 거절한다."""
        try:
            with tarfile.open(archive, "r:gz") as tar:
                members = tar.getmembers()
                names = {m.name for m in members}
                if (not names >= {DB_MEMBER, MANIFEST_MEMBER}
                        or any(not m.isfile() or not is_allowed_member(m.name) for m in members)):
                    raise AppError("backup.invalid", {"archive": archive.name})
                manifest = json.load(tar.extractfile(MANIFEST_MEMBER))
                if manifest.get("format") != FORMAT_VERSION:
                    raise AppError("backup.invalid", {"archive": archive.name})
                count = 0
                for m in members:
                    target = stage / m.name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with tar.extractfile(m) as src, open(target, "wb") as dst:
                        shutil.copyfileobj(src, dst)
                    count += m.name.startswith(ORIGINALS_PREFIX)
                return count
        except (tarfile.TarError, EOFError, ValueError, OSError) as exc:
            raise AppError("backup.invalid", {"archive": archive.name}) from exc

    def _swap_originals(self, stage: Path) -> None:
        self._originals.mkdir(parents=True, exist_ok=True)
        for entry in self._originals.iterdir():
            if entry != stage and entry.name.startswith(".restore-"):
                continue
            if entry != stage:
                shutil.rmtree(entry) if entry.is_dir() else entry.unlink()
        source = stage / "originals"
        if source.is_dir():
            for sub in source.iterdir():
                os.replace(sub, self._originals / sub.name)

