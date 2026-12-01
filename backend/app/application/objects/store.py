"""객체 저장소 (FR105): 내용 지문으로 한 번만 저장하고, 압축하고, 앞 버전과의 차이만 저장한다."""
from __future__ import annotations

from app.application.ports.objects import ENC_DELTA, ENC_FULL, ObjectRepository, ObjectRow
from app.domain.line_delta import (
    apply_delta, content_hash, decode_delta, encode_delta, make_delta, pack_full, unpack_full,
)

MAX_DEPTH = 10  # 전체본에서 차이를 몇 번까지 이어도 되는가. 넘으면 전체본을 새로 둔다
MAX_DELTA_LINES = 50_000  # 너무 긴 글은 차이를 계산하지 않고 전체본으로 둔다


class ObjectStoreService:
    def __init__(self, repo: ObjectRepository, max_depth: int = MAX_DEPTH) -> None:
        self._repo = repo
        self._max_depth = max_depth

    def put_text(self, text: str, base_hash: str | None = None) -> str:
        """글을 저장하고 지문을 돌려준다. 참조를 하나 늘린다. 같은 글이 이미 있으면 새로 저장하지 않는다."""
        digest = content_hash(text)
        if self._repo.get(digest) is not None:
            self._repo.add_ref(digest)
            self._repo.count_dedup()
            return digest
        raw = len(text.encode("utf-8"))
        full = pack_full(text)
        row = ObjectRow(digest, "text", raw, len(full), ENC_FULL, None, 0, full, 1)
        base = self._repo.get(base_hash) if base_hash else None
        if base is not None and base.kind == "text" and base.depth < self._max_depth \
                and text.count("\n") < MAX_DELTA_LINES:
            data = encode_delta(make_delta(self.get_text(base.hash), text))
            if len(data) < len(full):
                row = ObjectRow(digest, "text", raw, len(data), ENC_DELTA, base.hash, base.depth + 1, data, 1)
        self._repo.insert(row)
        return digest

    def get_text(self, hash: str) -> str:
        chain: list[ObjectRow] = []
        cursor: str | None = hash
        while cursor is not None:
            row = self._repo.get(cursor)
            if row is None:
                raise KeyError(cursor)
            chain.append(row)
            if len(chain) > self._max_depth + 1:
                raise ValueError("delta chain too long")
            cursor = row.base_hash if row.encoding == ENC_DELTA else None
        text = unpack_full(chain[-1].data)
        for row in reversed(chain[:-1]):
            text = apply_delta(text, decode_delta(row.data))
        return text

    def stats(self) -> dict:
        s = self._repo.stats()
        raw, stored = s["raw_bytes"], s["stored_bytes"]
        return {**s, "saved_ratio": round(1 - stored / raw, 4) if raw else 0.0}
