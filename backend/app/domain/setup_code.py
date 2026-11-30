"""최초 설정 코드(FR50). 데이터베이스에는 지문(SHA-256)만 둔다."""
import hashlib
import hmac
import re


def _normalize(code: str) -> str:
    return re.sub(r"[\s\-]", "", code or "").upper()


def hash_code(code: str) -> str:
    return hashlib.sha256(_normalize(code).encode()).hexdigest()


def matches(code: str, stored_hash: str | None) -> bool:
    if not code or not stored_hash:
        return False
    return hmac.compare_digest(hash_code(code), stored_hash)


def format_code(raw: str) -> str:
    return "-".join(raw[i:i + 4] for i in range(0, len(raw), 4))
