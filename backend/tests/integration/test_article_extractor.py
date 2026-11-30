"""FR06 기사 본문 뽑기: 실제 trafilatura. 데이터베이스는 쓰지 않는다."""
from app.adapters.outbound.web_fetch.extractor import TrafilaturaExtractor

ARTICLE = """<html><head><title>브랜드 리뉴얼, 소비자 반응은 - 예시일보</title>
<meta property="og:title" content="브랜드 리뉴얼, 소비자 반응은"></head><body>
<nav>메뉴 홈 로그인</nav>
<article><h1>브랜드 리뉴얼, 소비자 반응은</h1>
<p>한 화장품 회사가 로고와 포장을 모두 바꾸는 브랜드 리뉴얼을 진행했다. 소비자 조사에서는 새 디자인이 더 세련되었다는 응답이 많았다.</p>
<p>전문가들은 리뉴얼이 단순한 디자인 변경이 아니라 브랜드 가치를 다시 정의하는 일이라고 설명한다. 이번 사례는 다른 기업에도 참고가 될 전망이다.</p>
<p>회사 관계자는 앞으로도 소비자 의견을 반영해 제품을 개선하겠다고 밝혔다.</p></article>
<footer>저작권 예시일보</footer></body></html>"""


def test_extracts_body_and_title():
    a = TrafilaturaExtractor().extract(ARTICLE, "https://news.example.com/a")
    assert "브랜드 리뉴얼을 진행했다" in a.markdown and "소비자 의견을 반영" in a.markdown
    assert "메뉴 홈 로그인" not in a.markdown
    assert a.title and "브랜드 리뉴얼" in a.title


def test_empty_page_gives_empty_markdown():
    assert TrafilaturaExtractor().extract("<html><body></body></html>", "https://a.example.com").markdown == ""
