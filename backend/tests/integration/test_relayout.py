"""다시 배치: 카테고리 자리 번호를 빈틈없이 다시 주고, 모든 별을 새 배치 번호로 다시 쓴다 (설계 §9.1-9)."""
import psycopg

from app.adapters.outbound.postgres.repositories import REPOSITORY_FACTORIES
from app.adapters.outbound.postgres.unit_of_work import PostgresUnitOfWork
from app.application.galaxy.relayout import RelayoutGalaxy, RequestRelayout
from app.domain.relayout import plan_categories
from tests.eval.seed import insert_category, insert_document, owner_id, uncategorized_id
from tests.integration.fresh_db import own_db_url  # noqa: F401


def test_relayout_rewrites_centres_and_stars_with_a_new_version(own_db_url):
    with psycopg.connect(own_db_url) as c:
        owner_id(c)
        a = insert_category(c, "가", slot_index=5, center=(9.0, 0.0, 9.0))
        b = insert_category(c, "나", slot_index=9, center=(8.0, 0.0, 8.0))
        merged = insert_category(c, "다", slot_index=1, center=(7.0, 0.0, 7.0))
        c.execute("UPDATE categories SET merged_into_id = %s WHERE id = %s", (a, merged))
        d1, _ = insert_document(c, "하나", "x", category_id=a)
        d2, _ = insert_document(c, "둘", "y", category_id=b)
        d3, _ = insert_document(c, "셋", "z", category_id=b, deleted=True)
        for d in (d1, d2, d3):
            c.execute("INSERT INTO star_positions (document_id, x, y, z) VALUES (%s, 1, 1, 1)", (d,))
        c.commit()
        unc = uncategorized_id(c)
    factory = lambda: PostgresUnitOfWork(lambda: psycopg.connect(own_db_url), REPOSITORY_FACTORIES)  # noqa: E731
    job = RequestRelayout(factory).run()
    summary = RelayoutGalaxy(factory).run(job, {})
    assert summary["layout_version"] == 2 and summary["stars"] == 3
    with psycopg.connect(own_db_url) as c:
        slots = dict(c.execute("SELECT id, slot_index FROM categories").fetchall())
        assert slots[unc] is None and slots[merged] is None and (slots[a], slots[b]) == (1, 2)
        expected = plan_categories({unc: 0, a: 1, b: 1}, unc)
        center = c.execute("SELECT center_x, center_y, center_z FROM categories WHERE id = %s", (b,)).fetchone()
        assert center == expected[b].center
        stars = c.execute("SELECT document_id, x, layout_version FROM star_positions ORDER BY document_id").fetchall()
        assert all(v == 2 for _, _, v in stars) and all(x != 1 for _, x, _ in stars)
        kind, lane = c.execute("SELECT kind, lane FROM jobs WHERE id = %s", (job,)).fetchone()
        assert (kind, lane) == ("relayout", "ingest")
        assert c.execute("SELECT count(*) FROM audit_log WHERE action = 'galaxy.relayout'").fetchone()[0] == 1
    assert RelayoutGalaxy(factory).run(job, {})["layout_version"] == 3  # 다시 해도 된다
