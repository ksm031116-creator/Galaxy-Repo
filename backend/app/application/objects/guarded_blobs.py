"""원본 파일 저장소를 감싸, 어떤 자료나 변경이 아직 가리키는 파일은 지우지 않는다 (FR103, FR108).

자료를 완전히 지울 때 현재 원본만 지우면 다른 자료의 옛 변경이 쓰는 같은 파일이 사라질 수 있다. 지울 때마다 참조를 확인한다.
"""
from collections.abc import Callable


class ReferenceGuardedBlobs:
    def __init__(self, inner, uow_factory: Callable) -> None:
        self._inner = inner
        self._uow = uow_factory

    def delete(self, sha256: str) -> None:
        with self._uow() as uow:
            if uow.revisions.original_is_referenced(sha256):
                return
        self._inner.delete(sha256)

    def list_blobs(self) -> list[tuple[str, float]]:
        return self._inner.list_blobs()

    def __getattr__(self, name: str):
        return getattr(self._inner, name)
