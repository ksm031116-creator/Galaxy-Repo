"""원본 파일 저장소: 임시 이름으로 받으며 지문을 계산하고, 지문 이름으로 바꿔 둔다(설계 §4.2). 원본은 고치지 않는다."""
import hashlib
import os
import re
import uuid
from pathlib import Path
from typing import BinaryIO

from app.application.ports.ingest import ReceivedFile, TooLarge

_CHUNK = 1024 * 1024
_SHA = re.compile(r"^[0-9a-f]{64}$")


class FileBlobStore:
    def __init__(self, root: str) -> None:
        self._root = Path(root)
        self._tmp = self._root / ".tmp"

    def _final(self, sha256: str) -> Path:
        if not _SHA.match(sha256):
            raise ValueError("bad hash")
        return self._root / sha256[:2] / sha256

    def receive(self, stream: BinaryIO, limit: int) -> ReceivedFile:
        self._tmp.mkdir(parents=True, exist_ok=True)
        token = uuid.uuid4().hex
        tmp = self._tmp / token
        digest, size, head = hashlib.sha256(), 0, b""
        try:
            with open(tmp, "wb") as out:
                while True:
                    block = stream.read(_CHUNK)
                    if not block:
                        break
                    size += len(block)
                    if size > limit:
                        raise TooLarge()
                    if len(head) < 16:
                        head = (head + block)[:16]
                    digest.update(block)
                    out.write(block)
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
        return ReceivedFile(token, digest.hexdigest(), size, head)

    def commit(self, received: ReceivedFile) -> None:
        tmp = self._tmp / received.token
        final = self._final(received.sha256)
        if final.exists():
            tmp.unlink(missing_ok=True)
            return
        final.parent.mkdir(parents=True, exist_ok=True)
        os.replace(tmp, final)  # 한 번에 바뀌므로 반쪽짜리 파일이 지문 이름으로 남지 않는다

    def discard(self, received: ReceivedFile) -> None:
        (self._tmp / received.token).unlink(missing_ok=True)

    def path(self, sha256: str) -> str:
        return str(self._final(sha256))

    def head(self, sha256: str, n: int = 16) -> bytes:
        with open(self._final(sha256), "rb") as f:
            return f.read(n)

    def exists(self, sha256: str) -> bool:
        return self._final(sha256).is_file()

    def delete(self, sha256: str) -> None:
        self._final(sha256).unlink(missing_ok=True)
