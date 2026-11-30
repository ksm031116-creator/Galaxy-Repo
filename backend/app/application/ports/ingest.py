"""올리기·변환·색인·기사 가져오기에 쓰는 바깥 도구 포트들."""
from dataclasses import dataclass
from typing import BinaryIO, Protocol


class TooLarge(Exception):
    pass


@dataclass(frozen=True)
class ChunkRecord:
    ord: int
    heading_path: str
    text: str
    bigrams: list[str]
    embedding: list[float] | None = None


@dataclass(frozen=True)
class ReceivedFile:
    token: str  # 임시 파일 표시
    sha256: str
    size: int
    head: bytes  # 앞 16바이트(형식 판별용)


class BlobStore(Protocol):
    def receive(self, stream: BinaryIO, limit: int) -> ReceivedFile:
        """임시 이름으로 받으면서 지문을 계산한다. limit 을 넘으면 임시 파일을 지우고 TooLarge."""

    def commit(self, received: ReceivedFile) -> None:
        """임시 파일을 지문 이름으로 바꾼다(이미 있으면 임시 파일만 지운다)."""

    def discard(self, received: ReceivedFile) -> None: ...
    def path(self, sha256: str) -> str: ...
    def head(self, sha256: str, n: int = 16) -> bytes: ...
    def exists(self, sha256: str) -> bool: ...
    def delete(self, sha256: str) -> None: ...


class ConversionError(Exception):
    """변환 실패. code 는 status_detail 에 들어간다(예: convert.timeout)."""

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code = code


@dataclass(frozen=True)
class ConversionResult:
    markdown: str
    converter: str
    quality_note: str | None = None


class Converter(Protocol):
    def convert(self, path: str, file_name: str) -> ConversionResult:
        """실패하면 ConversionError."""


class Embedder(Protocol):
    model_name: str

    def embed_passages(self, texts: list[str]) -> list[list[float]]: ...
    def embed_query(self, text: str) -> list[float]: ...


class FetchError(Exception):
    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code = code


@dataclass(frozen=True)
class FetchedPage:
    final_url: str
    html: str


class WebFetcher(Protocol):
    def fetch(self, url: str) -> FetchedPage:
        """주소 검사를 포함해 가져온다. 실패하면 FetchError(fetch.blocked | fetch.failed | fetch.too_large | fetch.timeout)."""


@dataclass(frozen=True)
class Article:
    title: str | None
    markdown: str


class ArticleExtractor(Protocol):
    def extract(self, html: str, url: str) -> Article: ...


@dataclass(frozen=True)
class ProcessResult:
    returncode: int
    stdout: bytes
    stderr: bytes
    timed_out: bool = False


class ProcessRunner(Protocol):
    """바깥 프로그램 실행 기반 포트(설계 §3.3). 변환기와 Claude 어댑터가 함께 쓴다.
    stdin 을 주면 표준 입력으로 넣고, 없으면 빈 입력(DEVNULL)이다."""

    def run(self, args: list[str], *, timeout: float, memory_limit_bytes: int | None = None,
            env: dict[str, str] | None = None, cwd: str | None = None,
            stdin: bytes | None = None) -> ProcessResult: ...
