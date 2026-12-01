"""객체 저장소 포트 (FR105). 진짜 구현은 adapters/outbound/postgres/objects.py (`objects` 표)."""
from dataclasses import dataclass
from typing import Protocol

KIND_GC_OBJECTS = "gc_objects"
ENC_FULL = "zlib"
ENC_DELTA = "delta"


@dataclass(frozen=True)
class ObjectRow:
    hash: str
    kind: str
    raw_size: int
    stored_size: int
    encoding: str
    base_hash: str | None
    depth: int
    data: bytes
    ref_count: int = 0


class ObjectRepository(Protocol):
    def get(self, hash: str) -> ObjectRow | None: ...
    def insert(self, row: ObjectRow) -> None:
        """ref_count 는 row 의 값으로 넣는다."""

    def add_ref(self, hash: str) -> None: ...
    def count_dedup(self) -> None:
        """내용이 같아 새로 저장하지 않은 횟수를 하나 올린다."""

    def stats(self) -> dict:
        """objects, full_objects, delta_objects, raw_bytes, stored_bytes, deduplicated"""

    def recount_refs(self) -> None:
        """ref_count 를 실제 참조(버전 스냅샷의 body_hash)로 다시 센다. 정리 작업만 쓴다."""

    def delete_unreferenced_once(self) -> int:
        """ref_count 가 0 이고 다른 객체의 기준이 아닌 객체를 지우고 개수를 돌려준다."""

    def lock_for_gc(self) -> None:
        """정리하는 동안 새 객체가 끼어들지 못하게 한다."""


class BlobInventory(Protocol):
    def list_blobs(self) -> list[tuple[str, float]]:
        """(지문, 마지막 수정 시각(초))"""
