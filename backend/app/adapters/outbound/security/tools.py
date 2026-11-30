"""비밀번호 해시(Argon2id), 로그인 상태 값, 설정 코드, 시계의 진짜 구현."""
import hashlib
import secrets
from datetime import datetime, timezone

from argon2 import PasswordHasher as _Argon2
from argon2.exceptions import InvalidHashError, VerificationError

# 설정 코드에 쓰는 글자: 헷갈리는 0/O/1/I/L 은 뺀다
_CODE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"


class Argon2Hasher:
    """OWASP 권고(메모리 19MiB, 반복 2, 병렬 1) 이상."""

    def __init__(self) -> None:
        self._ph = _Argon2(time_cost=2, memory_cost=19 * 1024, parallelism=1)

    def hash(self, password: str) -> str:
        return self._ph.hash(password)

    def verify(self, password_hash: str, password: str) -> bool:
        try:
            return self._ph.verify(password_hash, password)
        except (VerificationError, InvalidHashError):
            return False


class RandomSessionTokens:
    def new_token(self) -> str:
        return secrets.token_urlsafe(32)

    def digest(self, token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()


class RandomSetupCodes:
    def new_code(self) -> str:
        return "".join(secrets.choice(_CODE_ALPHABET) for _ in range(16))


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(timezone.utc)
