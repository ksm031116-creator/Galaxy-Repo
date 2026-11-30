"""papers 표 저장소(FR82)와, 내려받은 PDF 를 자료 줄에 붙이는 일."""
from psycopg.rows import dict_row

from app.domain.paper_records import PaperInfo

_COLS = "title, authors, year, venue, doi, arxiv_id, landing_url, pdf_url, open_access, license"


def paper_view(row: dict | None) -> dict | None:
    """API_CONTRACT 의 `paper` 모양."""
    if row is None:
        return None
    return {**{k: row[k] for k in ("title", "year", "venue", "doi", "arxiv_id", "landing_url", "pdf_url",
                                   "license")},
            "authors": list(row["authors"] or []), "open_access": bool(row["open_access"])}


class PgPaperRepository:
    def __init__(self, conn) -> None:
        self._c = conn

    def get(self, doc_id: int) -> dict | None:
        cur = self._c.cursor(row_factory=dict_row)
        cur.execute(f"SELECT {_COLS} FROM papers WHERE document_id = %s", (doc_id,))
        return paper_view(cur.fetchone())

    def upsert(self, doc_id: int, info: PaperInfo, *, pdf_url: str | None) -> None:
        self._c.execute(
            "INSERT INTO papers (document_id, title, authors, year, venue, doi, arxiv_id, landing_url, pdf_url, "
            "open_access, license, source) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
            "ON CONFLICT (document_id) DO UPDATE SET title = EXCLUDED.title, authors = EXCLUDED.authors, "
            "year = EXCLUDED.year, venue = EXCLUDED.venue, doi = EXCLUDED.doi, arxiv_id = EXCLUDED.arxiv_id, "
            "landing_url = EXCLUDED.landing_url, pdf_url = EXCLUDED.pdf_url, open_access = EXCLUDED.open_access, "
            "license = EXCLUDED.license, source = EXCLUDED.source, updated_at = now()",
            (doc_id, info.title, list(info.authors), info.year, info.venue, info.doi, info.arxiv_id, info.landing_url,
             pdf_url, info.open_access, info.license, info.source))

    def attach_original(self, doc_id: int, content_hash: str, original_name: str, mime: str, size_bytes: int) -> None:
        self._c.execute(
            "UPDATE documents SET content_hash = %s, original_name = %s, mime = %s, size_bytes = %s, "
            "updated_at = now() WHERE id = %s", (content_hash, original_name, mime, size_bytes, doc_id))
