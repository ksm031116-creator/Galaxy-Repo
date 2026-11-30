"""기사 본문 뽑기(ArticleExtractor): trafilatura."""
from app.application.ports.ingest import Article


class TrafilaturaExtractor:
    def extract(self, html: str, url: str) -> Article:
        import trafilatura

        text = trafilatura.extract(html, url=url, output_format="markdown", include_tables=True,
                                   include_comments=False, favor_recall=True) or ""
        meta = trafilatura.extract_metadata(html, default_url=url)
        title = (meta.title or "").strip() if meta else ""
        return Article(title or None, text.replace("\x00", ""))
