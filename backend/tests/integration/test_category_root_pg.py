"""FR116·FR117 분류 뿌리와 가져올 때 제목을 PostgreSQL 위에서: 올리기, AI 정리(뿌리 밖 답을 강제), analyze=false, PATCH, 마이그레이션."""
import json

import psycopg

from app.adapters.outbound.postgres.analysis_store import PgAnalysisStore
from app.application.ports.ingest import ProcessResult
from tests.integration.ygg_support import GET, POST, ygg  # noqa: F401

ROOT = "학습 > 텍스트 처리"
MD = "# 토큰화\n\n한국어 형태소 분석기 메모\n".encode()
CODE = b"def tokenize(text):\n    return text.split()\n"


def answer_with_path(claude, path):
    """가짜 claude 가 AI 정리에 항상 이 경로(뿌리 밖일 수 있다)를 답하게 한다."""
    original = claude.run

    def run(args, **kw):
        res = original(args, **kw)
        env = json.loads(res.stdout)
        data = env["structured_output"]
        if "new_category_path" in data:
            data["new_category_path"] = path
            data["category_id"] = None
        return ProcessResult(res.returncode, json.dumps(env, ensure_ascii=False).encode(), res.stderr)

    claude.run = run


def post_file(ygg, name, data, form):
    r = ygg.client.post("/api/documents/files", headers=POST, data=form,
                        files=[("files", (name, data, "application/octet-stream"))])
    assert r.status_code == 200, r.text
    return r.json()["items"][0]


def names_of(category):
    return [p["name"] for p in category["path"]]


def detail(ygg, doc):
    return ygg.client.get(f"/api/documents/{doc}", headers=GET).json()


def test_document_stays_under_its_root_after_the_ai_answers_outside_it(ygg):
    answer_with_path(ygg.claude, ["연구", "논문"])
    item = post_file(ygg, "tok.md", MD, {"category_root": ROOT})
    doc = item["document"]["id"]
    assert names_of(item["document"]["category"]) == ["학습", "텍스트 처리"]  # 올리자마자 뿌리에 있다
    row = ygg.q("SELECT category_root_id, category_id, category_locked, category_by FROM documents WHERE id = %s", doc)[0]
    assert row[0] == row[1] and row[2] is False and row[3] is None
    ygg.settle()
    d = detail(ygg, doc)
    assert d["status"] == "done" and d["category_by"] == "ai" and d["locks"]["category"] is False
    assert names_of(d["category"])[:2] == ["학습", "텍스트 처리"] and names_of(d["category"])[2:] == ["연구", "논문"]
    assert d["category_root"]["name"] == "텍스트 처리" and names_of(d["category_root"]) == ["학습", "텍스트 처리"]
    # 뿌리 밖에 새 최상위 카테고리 "연구"가 생기지 않았다
    assert ygg.q("SELECT count(*) FROM categories WHERE name = '연구' AND parent_id IS NULL")[0][0] == 0
    # 모델에게는 뿌리와 그 아래만 보였다
    assert '"path": ["학습", "텍스트 처리"]' in ygg.claude.calls[0]["stdin"]
    assert '"name": "학습"' not in ygg.claude.calls[0]["stdin"]  # 뿌리 위쪽은 보이지 않는다


def test_code_file_uploaded_without_analysis_sits_in_its_root_with_its_title_and_no_title_change(ygg):
    item = post_file(ygg, "__init__.py", CODE, {"analyze": "false", "category_root": ROOT, "title": "ga/pkg/__init__.py"})
    doc = item["document"]["id"]
    ygg.settle()
    d = detail(ygg, doc)
    assert d["status"] == "done" and d["title"] == "ga/pkg/__init__.py" and d["summary"] is None
    assert names_of(d["category"]) == ["학습", "텍스트 처리"] and d["locks"] == {"title": False, "summary": False, "category": False}
    assert ygg.q("SELECT count(*) FROM jobs WHERE kind = 'analyze'")[0][0] == 0
    assert ygg.q("SELECT count(*) FROM document_versions WHERE document_id = %s", doc)[0][0] == 0
    log = ygg.client.get("/api/yggdrasil/log", params={"document_id": doc}, headers=GET).json()["items"]
    assert [c["action"] for c in log] == ["created"]  # "제목을 고침" 변경이 없다
    assert ygg.client.get("/api/documents", headers=GET).json()["items"][0].get("category_root") is None  # 목록에는 없다


def test_title_for_several_files_and_a_bad_root_are_400_and_store_nothing(ygg):
    r = ygg.client.post("/api/documents/files", headers=POST, data={"title": "둘"},
                        files=[("files", ("a.py", b"a = 1\n", "text/plain")), ("files", ("b.py", b"b = 1\n", "text/plain"))])
    assert r.status_code == 400 and r.json()["error"]["code"] == "request.invalid"
    for form in ({"category_root": "a > > b"}, {"category_root": "a > b > c > d > e"}, {"category_root": "미분류"},
                 {"title": "가" * 121}):
        r = ygg.client.post("/api/documents/files", headers=POST, data=form, files=[("files", ("a.py", b"a = 1\n", "text/plain"))])
        assert r.status_code == 400 and r.json()["error"]["code"] == "request.invalid", form
    assert ygg.q("SELECT count(*) FROM documents")[0][0] == 0
    assert ygg.q("SELECT count(*) FROM categories")[0][0] == 1  # 미분류뿐이다


def test_duplicate_upload_changes_nothing_and_the_root_is_reused(ygg):
    first = post_file(ygg, "a.py", CODE, {"analyze": "false", "category_root": ROOT})
    n = ygg.q("SELECT count(*) FROM categories")[0][0]
    again = post_file(ygg, "a.py", CODE, {"analyze": "false", "category_root": "다른 > 곳", "title": "다름"})
    assert again["result"] == "duplicate" and again["document"]["title"] == first["document"]["title"]
    assert ygg.q("SELECT count(*) FROM categories")[0][0] == n
    other = post_file(ygg, "b.py", CODE + b"# b\n", {"analyze": "false", "category_root": "학습>텍스트처리"})
    assert other["document"]["category"]["id"] == first["document"]["category"]["id"] and \
        ygg.q("SELECT count(*) FROM categories")[0][0] == n


def test_patch_sets_moves_and_clears_the_root_and_reanalyze_stays_inside(ygg):
    answer_with_path(ygg.claude, ["연구", "논문"])
    doc = ygg.upload("plain.md", MD)
    ygg.settle()
    before = detail(ygg, doc)
    assert names_of(before["category"]) == ["연구", "논문"] and before["category_root"] is None
    r = ygg.client.patch(f"/api/documents/{doc}", headers=POST,
                         json={"row_version": before["row_version"], "category_root": ROOT})
    assert r.status_code == 200, r.text
    d = r.json()
    assert names_of(d["category"]) == ["학습", "텍스트 처리"] and d["category_root"]["name"] == "텍스트 처리"
    assert d["locks"]["category"] is False and d["row_version"] > before["row_version"]
    assert ygg.client.post(f"/api/documents/{doc}/reanalyze", headers=POST).status_code == 202
    ygg.settle()
    after = detail(ygg, doc)
    assert names_of(after["category"])[:2] == ["학습", "텍스트 처리"] and names_of(after["category"])[2:] == ["연구", "논문"]
    # 뿌리만 없애면 카테고리는 그대로
    cleared = ygg.client.patch(f"/api/documents/{doc}", headers=POST,
                               json={"row_version": after["row_version"], "category_root": None}).json()
    assert cleared["category_root"] is None and cleared["category"]["id"] == after["category"]["id"]
    bad = ygg.client.patch(f"/api/documents/{doc}", headers=POST,
                           json={"row_version": cleared["row_version"], "category_root": "a > > b"})
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "request.invalid"


def test_a_deleted_root_category_means_no_root(ygg):
    answer_with_path(ygg.claude, ["연구", "논문"])
    item = post_file(ygg, "gone.md", MD, {"category_root": ROOT, "analyze": "false"})
    doc = item["document"]["id"]
    ygg.settle()
    root = ygg.q("SELECT category_root_id FROM documents WHERE id = %s", doc)[0][0]
    ygg.q("UPDATE categories SET deleted_at = now() WHERE id = %s RETURNING id", root)
    assert detail(ygg, doc)["category_root"] is None
    assert ygg.client.post(f"/api/documents/{doc}/reanalyze", headers=POST).status_code == 202
    ygg.settle()
    assert names_of(detail(ygg, doc)["category"]) == ["연구", "논문"]  # 뿌리가 없는 것처럼 지금과 똑같이 동작한다


def test_store_reports_rooted_documents_for_the_review(ygg):
    doc = post_file(ygg, "r.py", CODE, {"analyze": "false", "category_root": ROOT})["document"]["id"]
    root = ygg.q("SELECT category_root_id FROM documents WHERE id = %s", doc)[0][0]
    with psycopg.connect(ygg.url) as c:
        store = PgAnalysisStore(c)
        assert store.category_roots_in_use() == {root}
        assert store.document_roots_in(root) == {doc: root}
        d = store.load_document(doc)
        assert d.category_root_id == root
        c.execute("UPDATE documents SET category_locked = true WHERE id = %s", (doc,))
        assert store.document_roots_in(root) == {}  # 잠긴 자료는 재정리가 옮기지 않는다
