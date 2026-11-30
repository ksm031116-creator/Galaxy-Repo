"""백업 묶음 규칙 (FR73). 이름 짓기와 "무엇이 들어가도 되는가"만 정한다.

묶음 안에는 데이터베이스 내보내기(`db.pgdump`), 설명 파일(`manifest.json`), 원본 파일(`originals/..`)만 있다.
`.env`, Claude 토큰, 모델 파일, claude-home 은 처음부터 넣을 곳이 없고, 복원할 때도 이 목록 밖의 이름은 거절한다.
"""
from __future__ import annotations

import posixpath
import re
from datetime import datetime

DB_MEMBER = "db.pgdump"
MANIFEST_MEMBER = "manifest.json"
ORIGINALS_PREFIX = "originals/"
FORMAT_VERSION = 1
_NAME = re.compile(r"^backup-\d{8}-\d{4}(?:-\d+)?\.tar\.gz$")
_ORIGINAL = re.compile(r"^originals/[0-9a-f]{2}/[0-9a-f]{64}$")


def backup_name(now: datetime, taken: set[str] | frozenset[str] = frozenset()) -> str:
    """`backup-20261201-0130.tar.gz`. 같은 분에 이미 있으면 `-2`, `-3` 을 붙인다."""
    base = now.strftime("backup-%Y%m%d-%H%M")
    name, n = f"{base}.tar.gz", 1
    while name in taken:
        n += 1
        name = f"{base}-{n}.tar.gz"
    return name


def is_backup_name(name: str) -> bool:
    return bool(_NAME.match(name))


def is_allowed_member(name: str) -> bool:
    """묶음 안에 있어도 되는 이름인가. 경로 탈출(`..`, 절대 경로)과 목록 밖의 이름은 안 된다."""
    if name in (DB_MEMBER, MANIFEST_MEMBER):
        return True
    return posixpath.normpath(name) == name and bool(_ORIGINAL.match(name))


def original_hash(member: str) -> str:
    return member.rsplit("/", 1)[-1]


def member_for_hash(sha256: str) -> str:
    return f"{ORIGINALS_PREFIX}{sha256[:2]}/{sha256}"
