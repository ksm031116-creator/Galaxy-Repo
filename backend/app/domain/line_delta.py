"""줄 단위 차이 저장 (FR105, 설계 YGGDRASIL_DIFF §3). 표준 라이브러리만 쓴다.

글은 "\\n" 으로만 나눈다(`text.split("\\n")`). 그러면 `"\\n".join(줄들)` 이 항상 원래 글이므로 끝 줄바꿈이 없는 글,
CRLF(줄 끝에 "\\r" 이 남는다), 빈 글, 아주 긴 줄도 바이트까지 같게 돌아온다.

차이(delta)는 목록이다: `("copy", 시작, 개수)`(기준 글의 줄 범위 복사) 또는 `("insert", [새 줄...])`.
저장 모양은 JSON 을 zlib 으로 압축한 바이트다. 전체본은 UTF-8 을 zlib 으로 압축한 바이트다.
"""
from __future__ import annotations

import hashlib
import json
import zlib
from difflib import SequenceMatcher

COMPRESS_LEVEL = 6

Op = tuple


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def pack_full(text: str) -> bytes:
    return zlib.compress(text.encode("utf-8"), COMPRESS_LEVEL)


def unpack_full(data: bytes) -> str:
    return zlib.decompress(data).decode("utf-8")


def make_delta(base: str, new: str) -> list[Op]:
    a, b = base.split("\n"), new.split("\n")
    head = 0
    limit = min(len(a), len(b))
    while head < limit and a[head] == b[head]:
        head += 1
    tail = 0
    while tail < limit - head and a[len(a) - 1 - tail] == b[len(b) - 1 - tail]:
        tail += 1
    ops: list[Op] = []

    def copy(start: int, count: int) -> None:
        if count <= 0:
            return
        if ops and ops[-1][0] == "copy" and ops[-1][1] + ops[-1][2] == start:
            ops[-1] = ("copy", ops[-1][1], ops[-1][2] + count)
        else:
            ops.append(("copy", start, count))

    def insert(lines: list[str]) -> None:
        if not lines:
            return
        if ops and ops[-1][0] == "insert":
            ops[-1] = ("insert", ops[-1][1] + lines)
        else:
            ops.append(("insert", list(lines)))

    copy(0, head)
    mid_a, mid_b = a[head:len(a) - tail], b[head:len(b) - tail]
    if mid_a and mid_b:
        for tag, i1, i2, j1, j2 in SequenceMatcher(None, mid_a, mid_b, autojunk=False).get_opcodes():
            if tag == "equal":
                copy(head + i1, i2 - i1)
            elif tag in ("replace", "insert"):
                insert(mid_b[j1:j2])
    else:
        insert(mid_b)
    copy(len(a) - tail, tail)
    return ops


def apply_delta(base: str, ops: list[Op]) -> str:
    a = base.split("\n")
    out: list[str] = []
    for op in ops:
        if op[0] == "copy":
            _, start, count = op
            if start < 0 or count < 0 or start + count > len(a):
                raise ValueError("delta copies outside of the base text")
            out.extend(a[start:start + count])
        elif op[0] == "insert":
            out.extend(op[1])
        else:
            raise ValueError("unknown delta operation")
    return "\n".join(out)


def encode_delta(ops: list[Op]) -> bytes:
    payload = [[1, op[1]] if op[0] == "insert" else [0, op[1], op[2]] for op in ops]
    return zlib.compress(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), COMPRESS_LEVEL)


def decode_delta(data: bytes) -> list[Op]:
    try:
        payload = json.loads(zlib.decompress(data).decode("utf-8"))
        ops: list[Op] = []
        for item in payload:
            if item[0] == 0:
                ops.append(("copy", int(item[1]), int(item[2])))
            elif item[0] == 1:
                ops.append(("insert", [str(x) for x in item[1]]))
            else:
                raise ValueError("unknown delta operation")
        return ops
    except (zlib.error, UnicodeDecodeError, json.JSONDecodeError, TypeError, IndexError) as exc:
        raise ValueError("broken delta") from exc
