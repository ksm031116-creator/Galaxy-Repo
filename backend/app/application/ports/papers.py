"""논문 가져오기에 쓰는 바깥 도구 포트 (FR80~82). 바깥 서비스를 부르는 일은 전부 이 포트 뒤에 있다."""
from dataclasses import dataclass
from typing import BinaryIO, Protocol

from app.domain.paper_records import PaperInfo

KIND_PAPER_FETCH = "paper_fetch"


class CatalogError(Exception):
    """조회 서비스가 일시적으로 쓸 수 없다(속도 제한, 서버 오류, 시간 초과). 다른 서비스로 넘어가거나 나중에 다시 한다."""

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code = code


class PaperCatalog(Protocol):
    """모두 찾으면 PaperInfo, 서비스가 "없다"고 답하면 None, 일시적 문제면 CatalogError."""

    def arxiv(self, arxiv_id: str) -> PaperInfo | None: ...
    def openalex(self, doi: str) -> PaperInfo | None: ...
    def semantic_scholar(self, identifier: str) -> PaperInfo | None:
        """identifier 는 `DOI:10.x/y` 또는 `ARXIV:2401.00001`."""


@dataclass
class DownloadedPdf:
    final_url: str
    file: BinaryIO  # 처음 위치로 감아 둔 임시 파일. 받는 쪽이 닫는다
    size: int


class PdfDownloader(Protocol):
    def download(self, url: str, limit: int) -> DownloadedPdf:
        """안전한 가져오기로 받는다. 실패하면 FetchError(fetch.blocked | fetch.failed | fetch.too_large | fetch.timeout)."""
