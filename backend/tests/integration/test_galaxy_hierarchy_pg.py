"""계층 배치와 GET /api/galaxy 의 새 칸 (FR118, PostgreSQL).

- 다시 배치는 새 규칙(나무 구조대로)으로 전체를 놓는다: 아래 카테고리 묶음이 부모 묶음 안에 있다.
- 응답의 카테고리마다 radius(묶음 반지름)와 total_document_count(아래까지 합친 자료 수).
- 규모: 카테고리 200개·자료 2,000개에서 응답 시간을 잰다(목표 0.1초대, 단언은 1초로 넉넉히).
"""
import math
import time
import uuid

import psycopg

from app.adapters.outbound.postgres.repositories import REPOSITORY_FACTORIES
from app.adapters.outbound.postgres.unit_of_work import PostgresUnitOfWork
from app.application.galaxy.read import GalaxyQueries
from app.application.galaxy.relayout import RelayoutGalaxy, RequestRelayout
from tests.eval.seed import owner_id, uncategorized_id
from tests.integration.fresh_db import own_db_url  # noqa: F401


def _cat(c, name, parent=None, depth=1):
    return c.execute(
        "INSERT INTO categories (name, parent_id, depth, color_index) VALUES (%s,%s,%s,0) RETURNING id",
        (name, parent, depth)).fetchone()[0]


def _docs(c, category_id, n, with_star=True):
    """자료 n 건을 한 번에 넣는다(조각 없이). with_star 면 (0,0,0)에 임시 별 자리를 준다."""
    ids = [r[0] for r in c.execute(
        "INSERT INTO documents (kind, original_name, content_hash, mime, size_bytes, title, category_id, status)"
        " SELECT 'memo', 'n' || g || '.md', md5(%s || g), 'text/markdown', 1, '자료 ' || g, %s, 'done'"
        " FROM generate_series(1, %s) g RETURNING id", (uuid.uuid4().hex, category_id, n)).fetchall()]
    if with_star:
        c.execute("INSERT INTO star_positions (document_id, x, y, z) SELECT unnest(%s::bigint[]), 0, 0, 0", (ids,))
    return ids


def _factory(url):
    return lambda: PostgresUnitOfWork(lambda: psycopg.connect(url), REPOSITORY_FACTORIES)


def test_relayout_nests_children_and_galaxy_reports_radius_and_totals(own_db_url):
    with psycopg.connect(own_db_url) as c:
        owner_id(c)
        research = _cat(c, "연구")
        forklift = _cat(c, "자율 지게차", research, 2)
        papers = _cat(c, "논문", forklift, 3)
        study = _cat(c, "학습")
        _docs(c, research, 2)
        _docs(c, forklift, 5)
        _docs(c, papers, 30)
        _docs(c, study, 4)
        c.commit()
    factory = _factory(own_db_url)
    RelayoutGalaxy(factory).run(RequestRelayout(factory).run(), {})
    g = GalaxyQueries(factory).get()
    cats = {c["id"]: c for c in g["categories"]}
    for child, parent in ((forklift, research), (papers, forklift)):
        d = math.dist(cats[child]["center"], cats[parent]["center"])
        assert d + cats[child]["radius"] <= cats[parent]["radius"] + 1e-3, (child, parent)
    d = math.dist(cats[research]["center"], cats[study]["center"])
    assert d >= cats[research]["radius"] + cats[study]["radius"] - 1e-3
    assert (cats[research]["total_document_count"], cats[forklift]["total_document_count"],
            cats[papers]["total_document_count"], cats[study]["total_document_count"]) == (37, 35, 30, 4)
    assert cats[research]["document_count"] == 2
    # 모든 별이 자기 카테고리 묶음 안에 있다
    for s in g["stars"]:
        cat = cats[s["category_id"]]
        assert math.dist(s["position"], cat["center"]) <= cat["radius"] + 1e-3


def test_star_born_at_is_the_first_authored_date_or_else_when_it_was_saved(own_db_url):
    """타임랩스(FR119): 가져온 자료는 원래 처음 기록된 날짜, 직접 올린 자료는 저장한 날짜에 별이 태어난다."""
    with psycopg.connect(own_db_url) as c:
        owner_id(c)
        cat = _cat(c, "연구")
        imported, uploaded = _docs(c, cat, 2)
        c.execute("UPDATE documents SET created_at = '2026-12-01T05:00:00Z' WHERE id = ANY(%s)", ([imported, uploaded],))
        # 두 번째 기록이 먼저 쓰였어도 가장 이른 날짜를 쓴다. 날짜가 없는 기록은 건너뛴다.
        c.execute("INSERT INTO change_marks (document_id, version_no, authored_at) VALUES"
                  " (%s, 1, '2025-10-02T03:00:00Z'), (%s, 2, '2025-09-10T07:09:59Z'), (%s, 3, NULL)",
                  (imported, imported, imported))
        c.commit()
    stars = {s["document_id"]: s for s in GalaxyQueries(_factory(own_db_url)).get()["stars"]}
    assert stars[imported]["born_at"].startswith("2025-09-10T07:09:59")
    assert stars[uploaded]["born_at"] == stars[uploaded]["created_at"]
    assert stars[uploaded]["born_at"].startswith("2026-12-01T05:00:00")


def test_pending_ring_sits_outside_the_whole_galaxy(own_db_url):
    with psycopg.connect(own_db_url) as c:
        owner_id(c)
        big = _cat(c, "큰 것")
        _docs(c, big, 1)
        c.execute("UPDATE categories SET center_x = 5000, center_y = 0, center_z = 0 WHERE id = %s", (big,))
        c.execute("UPDATE star_positions SET x = 5000 WHERE document_id IN"
                  " (SELECT id FROM documents WHERE category_id = %s)", (big,))
        _docs(c, uncategorized_id(c), 3, with_star=False)
        # 아직 정리 중인 자료만 "처리 중"이다. 정리 없이 끝난(done) 자료는 자기 카테고리 안에 놓인다.
        c.execute("UPDATE documents SET status = 'analyzing' WHERE id NOT IN (SELECT document_id FROM star_positions)")
        c.commit()
    g = GalaxyQueries(_factory(own_db_url)).get()
    cats = {c["id"]: c for c in g["categories"]}
    reach = max(math.hypot(c["center"][0], c["center"][2]) + c["radius"] for c in cats.values())
    pending = [s for s in g["stars"] if s["pending"]]
    assert pending and all(math.hypot(s["position"][0], s["position"][2]) > reach for s in pending)


def test_galaxy_with_200_categories_and_2000_documents_is_fast(own_db_url):
    with psycopg.connect(own_db_url) as c:
        owner_id(c)
        tops = [_cat(c, f"맨위 {i}") for i in range(2)]
        mids = [_cat(c, f"가운데 {i}", tops[i % 2], 2) for i in range(18)]
        leaves = [_cat(c, f"아래 {i}", mids[i % 18], 3) for i in range(180)]
        _docs(c, leaves[0], 300)
        for i, leaf in enumerate(leaves[1:]):
            _docs(c, leaf, 10 if i < 170 else 0)
        c.commit()
    factory = _factory(own_db_url)
    RelayoutGalaxy(factory).run(RequestRelayout(factory).run(), {})
    queries = GalaxyQueries(factory)
    queries.get()  # 데우기
    started = time.perf_counter()
    g = queries.get()
    elapsed = time.perf_counter() - started
    print(f"\nGET /api/galaxy (categories {len(g['categories'])}, stars {len(g['stars'])}): {elapsed * 1000:.1f} ms")
    assert len(g["categories"]) >= 200 and len(g["stars"]) >= 2000  # 같은 모듈의 앞 시험 자료도 함께 있다
    assert elapsed < 1.0
