"""버전·논문·관련 자료 시험용 가짜들. tests/unit/fakes.py 의 Store/FakeUow 에 저장소를 더한다."""
import io

from app.application.ports.ingest import FetchedPage, FetchError
from app.application.ports.papers import CatalogError, DownloadedPdf
from app.domain.related import cosine
from tests.unit.fakes import FakeUow, Store, now


class _VersionsRead:
    def __init__(self, s):
        self.s = s

    def _row(self, v):
        return dict(version_no=v["version_no"], snapshot=v["snapshot"], changed_by_kind=v["kind"],
                    changed_by=1, changed_by_login="owner", change_set_id=None, created_at=now())

    def list(self, doc_id):
        rows = [self._row(v) for v in self.s.versions if v["document_id"] == doc_id]
        return sorted(rows, key=lambda r: -r["version_no"])

    def get(self, doc_id, version_no):
        return next((r for r in self.list(doc_id) if r["version_no"] == version_no), None)

    def uncategorized_id(self):
        return 1

    def category_info(self, cid):
        c = self.s.categories.get(cid)
        if not c or c["deleted_at"]:
            return None
        return {"id": c["id"], "name": c["name"], "color_index": c["color_index"] or 0,
                "path": [{"id": c["id"], "name": c["name"]}]}


class _Papers:
    def __init__(self, s):
        self.s = s

    def get(self, doc_id):
        return self.s.papers.get(doc_id)

    def upsert(self, doc_id, info, *, pdf_url):
        self.s.papers[doc_id] = dict(title=info.title, authors=list(info.authors), year=info.year, venue=info.venue,
                                     doi=info.doi, arxiv_id=info.arxiv_id, landing_url=info.landing_url,
                                     pdf_url=pdf_url, open_access=info.open_access, license=info.license)

    def attach_original(self, doc_id, content_hash, original_name, mime, size_bytes):
        self.s.docs[doc_id].update(content_hash=content_hash, original_name=original_name, mime=mime,
                                   size_bytes=size_bytes)


class _Related:
    def __init__(self, s):
        self.s = s

    def scores(self, doc_id, model, min_score):
        mine = self.s.doc_embeddings.get(doc_id)
        if mine is None:
            return None
        out = {}
        for i, vec in self.s.doc_embeddings.items():
            d = self.s.docs.get(i)
            if i != doc_id and d and not d["deleted_at"] and cosine(mine, vec) >= min_score:
                out[i] = cosine(mine, vec)
        return out


class LaneUow(FakeUow):
    def __init__(self, store: Store):
        if not hasattr(store, "papers"):
            store.papers = {}
        super().__init__(store)
        self.versions_read = _VersionsRead(store)
        self.papers = _Papers(store)
        self.related = _Related(store)


class FakeCatalog:
    """source 별로 정해 둔 답을 돌려준다. 값이 예외면 던진다."""

    def __init__(self, arxiv=None, openalex=None, s2=None):
        self.answers = {"arxiv": arxiv, "openalex": openalex, "s2": s2}
        self.calls = []

    def _answer(self, name, arg):
        self.calls.append((name, arg))
        value = self.answers[name]
        if isinstance(value, Exception):
            raise value
        return value

    def arxiv(self, arxiv_id):
        return self._answer("arxiv", arxiv_id)

    def openalex(self, doi):
        return self._answer("openalex", doi)

    def semantic_scholar(self, identifier):
        return self._answer("s2", identifier)


class FakeDownloader:
    def __init__(self, files: dict | None = None):
        self.files = files or {}  # 주소 -> bytes 또는 FetchError
        self.urls = []

    def download(self, url, limit):
        self.urls.append(url)
        value = self.files.get(url, FetchError("fetch.failed", "http 404"))
        if isinstance(value, Exception):
            raise value
        return DownloadedPdf(url, io.BytesIO(value), len(value))


class FakePageFetcher:
    def __init__(self, html="<html></html>", error=None):
        self.html, self.error, self.urls = html, error, []

    def fetch(self, url):
        self.urls.append(url)
        if self.error:
            raise FetchError(self.error)
        return FetchedPage(url, self.html)


class FakeIndexer:
    def __init__(self):
        self.calls = []

    def index(self, doc_id, scope="all"):
        self.calls.append((doc_id, scope))


__all__ = ["LaneUow", "FakeCatalog", "FakeDownloader", "FakePageFetcher", "FakeIndexer", "CatalogError"]
