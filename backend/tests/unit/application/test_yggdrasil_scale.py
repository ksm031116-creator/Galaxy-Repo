"""Yggdrasil 목록·나무가 본문을 꺼내지 않고, 줄 수는 한 번만 센다 (가짜 저장소). 나무 필터와 고르는 기준(FR106 보완)."""
import hashlib
from datetime import datetime, timedelta, timezone

import pytest

from app.application.errors import AppError
from app.application.yggdrasil.line_stats import DiffStatsFiller
from app.application.yggdrasil.queries import YggdrasilQueries
from tests.unit.domain import commits_reference as reference

T0 = datetime(2026, 9, 1, tzinfo=timezone.utc)
# 카테고리: 1 학습 › 2 생성형 AI › 3 기말 과제, 1 › 4 다른 과목, 5 연구 › 6 빈 칸(자료 없음), 5 › 7 지운 카테고리
CATS = {1: (None, "학습", 0), 2: (1, "생성형 AI와 서비스개발", 1), 3: (2, "기말 과제", 2), 4: (1, "다른 과목", 3),
        5: (None, "연구", 4), 6: (5, "빈 칸", 5), 7: (5, "지운 카테고리", 6)}
DELETED_CATS = {7}


def h(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def path_of(cid):
    out = []
    while cid is not None:
        parent, name, _ = CATS[cid]
        out.insert(0, {"id": cid, "name": name})
        cid = parent
    return out


def code(n, extra=""):
    return "```python\n" + "\n".join(f"line {i}" for i in range(n)) + extra + "\n```\n"


class Data:
    def __init__(self):
        self.docs, self.versions, self.audit, self.marks, self.texts = {}, {}, [], {}, {}

    def add(self, doc_id, category_id, bodies, minute, *, name="m.py", ai_at=()):
        """bodies[0] 으로 넣고 bodies[1:] 로 차례로 고친다. ai_at 의 차례는 본문 없는 AI 정리 스냅샷."""
        when = T0 + timedelta(minutes=minute)
        self.audit.append({"at": when, "action": "document.created", "target_id": doc_id, "actor_kind": "user",
                           "actor_login_id": "owner", "detail": None})
        rows = []
        for i, body in enumerate(bodies[:-1], 1):
            when = when + timedelta(seconds=10)
            snap = {"title": f"t{doc_id}", "summary": "s", "keywords": [], "category_id": category_id}
            if i not in ai_at:
                snap["body_markdown"] = body
            rows.append({"version_no": i, "snapshot": snap, "changed_by_kind": "ai" if i in ai_at else "user",
                         "changed_by_login": "owner", "change_set_id": None, "created_at": when})
            self.audit.append({"at": when, "action": "document.updated", "target_id": doc_id, "actor_kind": "user",
                               "actor_login_id": "owner", "detail": None})
        self.versions[doc_id] = rows
        self.docs[doc_id] = {"id": doc_id, "kind": "file", "original_name": name, "content_hash": f"f{doc_id}",
                             "mime": None, "size_bytes": 1, "title": f"t{doc_id}", "summary": "s", "keywords": [],
                             "category_id": category_id, "markdown": bodies[-1], "created_at": T0 + timedelta(minutes=minute),
                             "updated_at": when, "uploader": {"id": 1, "login_id": "owner"},
                             "category": {"id": category_id, "name": CATS[category_id][1],
                                          "color_index": CATS[category_id][2], "path": path_of(category_id)}}
        for b in bodies:
            self.texts[h(b)] = b


class FakeYgg:
    def __init__(self, data: Data):
        self.d = data
        self.reads = 0

    def live_documents(self, *, document_id=None, category_ids=None, limit=None, order="recent"):
        docs = [d for d in self.d.docs.values() if not d.get("deleted_at")
                and (document_id is None or d["id"] == document_id)
                and (category_ids is None or d["category_id"] in category_ids)]
        docs.sort(key=lambda d: (d["updated_at"], d["id"]), reverse=True)
        if order == "commits":
            docs.sort(key=lambda d: len(self.d.versions[d["id"]]), reverse=True)
        out = [{**{k: v for k, v in d.items() if k != "markdown"}, "body_hash": h(d["markdown"])} for d in docs[:limit]]
        return out, len(docs)

    def live_documents_direct(self, category_ids, per_category):
        """그 카테고리에 바로 든 자료만, 카테고리마다 변경 많은 순(같으면 최근 순)으로 per_category 개까지."""
        self.direct_calls = getattr(self, "direct_calls", []) + [(list(category_ids), per_category)]
        live = [d for d in self.d.docs.values() if not d.get("deleted_at") and d["category_id"] in category_ids
                and d["category_id"] in CATS and d["category_id"] not in DELETED_CATS]
        live.sort(key=lambda d: (len(self.d.versions[d["id"]]), d["updated_at"], d["id"]), reverse=True)
        taken: dict[int, int] = {}
        out = []
        for d in live:
            if taken.get(d["category_id"], 0) < per_category:
                taken[d["category_id"]] = taken.get(d["category_id"], 0) + 1
                out.append({**{k: v for k, v in d.items() if k != "markdown"}, "body_hash": h(d["markdown"])})
        return out, len(live)

    def versions_for(self, ids):
        out = {}
        for i in ids:
            out[i] = []
            for v in self.d.versions[i]:
                snap = {k: x for k, x in v["snapshot"].items() if k != "body_markdown"}
                if "body_markdown" in v["snapshot"]:
                    snap["body_hash"] = h(v["snapshot"]["body_markdown"])
                out[i].append({**v, "snapshot": snap})
        return out

    def audit_for(self, ids):
        return list(self.d.audit)

    def live_categories(self):
        return [{"id": i, "parent_id": p, "name": n, "color_index": c} for i, (p, n, c) in sorted(CATS.items())
                if i not in DELETED_CATS]

    def live_counts_by_category(self):
        out = {}
        for d in self.d.docs.values():
            if not d.get("deleted_at"):
                row = out.setdefault(d["category_id"], {"category_id": d["category_id"], "documents": 0, "versions": 0})
                row["documents"] += 1
                row["versions"] += len(self.d.versions[d["id"]])
        return list(out.values())

    def texts_for(self, hashes):
        self.reads += len(set(hashes))
        return {x: self.d.texts[x] for x in hashes if x in self.d.texts}


class FakeStats:
    def __init__(self):
        self.rows, self.puts = {}, 0

    def get_many(self, keys):
        return {k: self.rows[k] for k in keys if k in self.rows}

    def put_many(self, counts):
        self.puts += len(counts)
        for k, v in counts.items():
            self.rows.setdefault(k, v)


class FakeTree:
    def descendants(self, cid):
        out, todo = [], [cid]
        while todo:
            c = todo.pop()
            out.append(c)
            todo += [k for k, v in CATS.items() if v[0] == c and k not in DELETED_CATS]
        return out if cid in CATS else []

    def exists(self, cid):
        return cid in CATS


class FakeMarks:
    def for_documents(self, ids):
        return {}


class FakeObjects:
    def stats(self):
        return {"objects": 0, "full_objects": 0, "delta_objects": 0, "raw_bytes": 0, "stored_bytes": 0, "deduplicated": 0}


class FakeRevisions:
    def original_totals(self):
        return {"files": 0, "bytes": 0}


class FakeVersionsRead:
    def uncategorized_id(self):
        return None

    def category_info(self, cid):
        return {"id": cid, "path": path_of(cid)} if cid in CATS else None


class FakeUow:
    def __init__(self, world):
        self.yggdrasil, self.diff_stats = world.ygg, world.stats
        self.versions_read = FakeVersionsRead()
        self.category_tree, self.change_marks = FakeTree(), FakeMarks()
        self.objects, self.revisions = FakeObjects(), FakeRevisions()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class World:
    def __init__(self, data):
        self.data, self.ygg, self.stats = data, FakeYgg(data), FakeStats()
        self.uow = lambda: FakeUow(self)
        self.q = YggdrasilQueries(self.uow, clock=lambda: T0)


@pytest.fixture
def world():
    d = Data()
    d.add(1, 3, [code(5), code(6), code(6, "\nx"), code(7)], 0, ai_at=(2,))   # 변경 4개, 기말 과제
    d.add(2, 2, [code(3), code(4)], 1)                                         # 변경 2개, 생성형 AI 바로 아래
    d.add(3, 4, [code(5), code(6)], 2)                                         # 1번과 같은 본문 쌍(5→6)
    d.add(4, 5, [code(2)], 3, name="n.md")                                      # 변경 1개, 연구
    d.add(5, 5, [code(2), code(9), code(1)], 4)                                # 변경 3개, 연구
    return World(d)


def reference_rows(world):
    rows = []
    for doc_id, d in world.data.docs.items():
        rows += reference.build_commits(d, world.data.versions[doc_id], world.data.audit)
    rows.sort(key=lambda c: (c["at"], c["document_id"], c["seq"]), reverse=True)
    return [{k: v for k, v in c.items() if k != "state"} for c in rows]


def test_log_and_tree_read_no_body_once_line_counts_are_filled(world):
    result = DiffStatsFiller(world.uow).run()
    assert result["computed"] > 0 and result["missing"] == 0
    world.ygg.reads = 0
    log = world.q.log(limit=50)
    tree = world.q.tree()
    assert world.ygg.reads == 0
    assert log["items"] == reference_rows(world)  # 응답이 고치기 전과 글자까지 같다
    assert tree["total_documents"] == 5 and sum(len(b["documents"]) for b in tree["branches"]) == 5


def test_line_counts_are_counted_once_and_only_for_the_page(world):
    world.q.log(limit=2)
    first_reads, first_puts = world.ygg.reads, world.stats.puts
    assert 0 < first_puts <= 2 and first_reads <= 4
    world.q.log(limit=2)
    assert (world.ygg.reads, world.stats.puts) == (first_reads, first_puts)  # 두 번째는 다시 세지 않는다


def test_same_body_pair_in_two_documents_is_one_key(world):
    DiffStatsFiller(world.uow).run()
    keys = set(world.stats.rows)
    assert (h(code(5)), h(code(6)), True) in keys
    total_commits = sum(len(v) + 1 for v in world.data.versions.values())
    assert len(keys) < total_commits


def test_filler_is_idempotent_and_respects_the_time_budget(world):
    ticks = iter(range(100))
    partial = DiffStatsFiller(world.uow, clock=lambda: next(ticks), batch=1).run(budget_seconds=1)
    assert partial["computed"] == 1 and partial["missing"] > 0
    rest = DiffStatsFiller(world.uow).run()
    assert rest["missing"] == 0 and DiffStatsFiller(world.uow).run()["computed"] == 0


def test_filler_failure_leaves_the_screen_correct(world):
    class Broken(FakeYgg):
        def texts_for(self, hashes):
            raise KeyError("object missing")
    world.ygg = Broken(world.data)
    with pytest.raises(KeyError):
        DiffStatsFiller(world.uow).run()
    world.ygg = FakeYgg(world.data)
    assert world.q.log(limit=50)["items"] == reference_rows(world)


def test_pages_and_filters_match_the_full_sorted_list(world):
    full = reference_rows(world)
    pages, cursor = [], None
    while True:
        page = world.q.log(limit=3, cursor=cursor)
        pages += page["items"]
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert pages == full
    assert world.q.log(document_id=5)["items"] == [c for c in full if c["document_id"] == 5]
    assert world.q.log(category_id=2)["items"] == [c for c in full if c["document_id"] in (1, 2)]
    assert world.q.log(actor="ai")["items"] == [c for c in full if c["actor"]["kind"] == "ai"]


def test_tree_keeps_the_documents_with_the_most_changes(world):
    tree = world.q.tree(max_documents=2)
    shown = [d["document"]["id"] for b in tree["branches"] for d in b["documents"]]
    assert sorted(shown) == [1, 5] and (tree["total_documents"], tree["shown_documents"]) == (5, 2)


def test_tree_ties_on_change_count_go_to_the_most_recent(world):
    tree = world.q.tree(max_documents=3)
    shown = sorted(d["document"]["id"] for b in tree["branches"] for d in b["documents"])
    assert shown == [1, 3, 5]  # 2 와 3 은 변경 2개씩, 3 이 더 최근에 바뀜


def test_tree_without_filter_has_one_branch_per_top_category(world):
    tree = world.q.tree()
    assert [b["category"]["name"] for b in tree["branches"]] == ["학습", "연구"]


def test_tree_with_category_uses_its_children_as_branches(world):
    tree = world.q.tree(category_id=1)
    names = {b["category"]["name"]: sorted(d["document"]["id"] for d in b["documents"]) for b in tree["branches"]}
    assert names == {"생성형 AI와 서비스개발": [1, 2], "다른 과목": [3]}
    assert (tree["total_documents"], tree["shown_documents"]) == (3, 3)
    one = world.q.tree(category_id=2)
    names = {b["category"]["name"]: sorted(d["document"]["id"] for d in b["documents"]) for b in one["branches"]}
    assert names == {"생성형 AI와 서비스개발": [2], "기말 과제": [1]}  # 바로 든 자료는 그 카테고리 이름의 가지
    branch_ids = {b["category"]["name"]: b["category"]["id"] for b in one["branches"]}
    assert branch_ids == {"생성형 AI와 서비스개발": 2, "기말 과제": 3}
    leaf = world.q.tree(category_id=3)
    assert [b["category"]["name"] for b in leaf["branches"]] == ["기말 과제"]
    doc = leaf["branches"][0]["documents"][0]["document"]
    assert doc["category_path"] == ["학습", "생성형 AI와 서비스개발", "기말 과제"]


def test_tree_with_category_limit_counts_inside_the_filter(world):
    tree = world.q.tree(category_id=1, max_documents=1)
    assert (tree["total_documents"], tree["shown_documents"]) == (3, 1)
    assert tree["branches"][0]["documents"][0]["document"]["id"] == 1


def test_tree_with_unknown_category_is_not_found(world):
    with pytest.raises(AppError) as e:
        world.q.tree(category_id=99)
    assert e.value.code == "category.not_found"


def test_diff_reads_only_the_two_bodies(world):
    DiffStatsFiller(world.uow).run()
    world.ygg.reads = 0
    commits = world.q.log(document_id=1)["items"]
    head = commits[0]
    d = world.q.diff(1, head["id"])
    assert world.ygg.reads <= 2
    assert d["body"]["comparable"] and (d["body"]["added"], d["body"]["removed"]) == (head["added_lines"],
                                                                                         head["removed_lines"])
    first = world.q.diff(1, commits[-1]["id"])
    assert first["from"] is None and first["body"]["added"] == 5


# ---- 첫 화면(카테고리가 가지인 나무)의 카테고리별 자료 수·변경 수 ----
def overview_rows(world):
    return {c["id"]: (c["documents"], c["commits"]) for c in world.q.overview()["categories"]}


def test_overview_lists_every_live_category_in_id_order_with_its_shape(world):
    out = world.q.overview()
    assert out["generated_at"] == "2026-09-01T00:00:00Z"
    assert [c["id"] for c in out["categories"]] == [1, 2, 3, 4, 5, 6]  # 지운 카테고리 7 은 없다
    assert out["categories"][1] == {"id": 2, "parent_id": 1, "name": "생성형 AI와 서비스개발", "color_index": 1,
                                    "documents": 2, "commits": 6}


def test_overview_adds_up_three_levels_of_categories(world):
    # 1번(변경 4, 분류 3), 2번(2, 분류 2), 3번(2, 분류 4), 4번(1, 분류 5), 5번(3, 분류 5)
    assert overview_rows(world) == {1: (3, 8), 2: (2, 6), 3: (1, 4), 4: (1, 2), 5: (2, 4), 6: (0, 0)}


def test_overview_leaves_out_trashed_documents(world):
    world.data.add(6, 3, [code(1), code(2), code(3)], 5)
    assert overview_rows(world)[1] == (4, 11)
    world.data.docs[6]["deleted_at"] = T0
    assert overview_rows(world) == {1: (3, 8), 2: (2, 6), 3: (1, 4), 4: (1, 2), 5: (2, 4), 6: (0, 0)}


def test_overview_with_no_documents_gives_zeros():
    w = World(Data())
    assert overview_rows(w) == {i: (0, 0) for i in (1, 2, 3, 4, 5, 6)}


def test_overview_commits_equal_the_tree_totals_and_the_full_log(world):
    for cid, (documents, commits) in overview_rows(world).items():
        tree = world.q.tree(category_id=cid, max_documents=1000)
        totals = [d["total_commits"] for b in tree["branches"] for d in b["documents"]]
        assert (documents, commits) == (tree["total_documents"], sum(totals))
        assert commits == len(world.q.log(category_id=cid, limit=200)["items"])


def test_overview_reads_no_body(world):
    world.ygg.reads = 0
    world.q.overview()
    assert world.ygg.reads == 0 and world.stats.puts == 0


# ---- 고른 카테고리에 바로 든 자료만 (direct_category_ids, max_per_category) ----
def direct_branches(tree):
    return {b["category"]["id"]: [d["document"]["id"] for d in b["documents"]] for b in tree["branches"]}


def test_tree_direct_gives_only_documents_directly_in_each_category(world):
    tree = world.q.tree(direct_category_ids=[2])
    assert direct_branches(tree) == {2: [2]}  # 아래 카테고리 3(기말 과제)의 자료 1 은 없다
    both = world.q.tree(direct_category_ids=[3, 2])
    assert [b["category"] for b in both["branches"]] == [
        {"id": 2, "name": "생성형 AI와 서비스개발", "color_index": 1}, {"id": 3, "name": "기말 과제", "color_index": 2}]
    assert direct_branches(both) == {2: [2], 3: [1]}
    doc = both["branches"][1]["documents"][0]
    assert doc["document"]["category_path"] == ["학습", "생성형 AI와 서비스개발", "기말 과제"]
    assert doc["total_commits"] == 4
    assert (both["total_documents"], both["shown_documents"]) == (2, 2)
    assert both["storage"] == world.q.tree()["storage"] and both["generated_at"] == "2026-09-01T00:00:00Z"


def test_tree_direct_caps_each_category_separately_by_change_count(world):
    world.data.add(6, 2, [code(1), code(2), code(3), code(4)], 6)  # 생성형 AI 바로 아래, 변경 4개
    tree = world.q.tree(direct_category_ids=[2, 5], max_per_category=1)
    assert direct_branches(tree) == {2: [6], 5: [5]}  # 카테고리마다 변경이 가장 많은 하나
    assert (tree["total_documents"], tree["shown_documents"]) == (4, 2)
    two = world.q.tree(direct_category_ids=[2, 5], max_per_category=2)
    assert direct_branches(two) == {2: [2, 6], 5: [4, 5]} and two["shown_documents"] == 4


def test_tree_direct_ties_on_change_count_go_to_the_most_recent(world):
    world.data.add(6, 5, [code(1), code(2), code(3)], 9)  # 5 와 같은 변경 3개, 더 최근
    tree = world.q.tree(direct_category_ids=[5], max_per_category=1)
    assert direct_branches(tree) == {5: [6]}


def test_tree_direct_leaves_out_trashed_documents_and_skips_unknown_ids(world):
    world.data.docs[5]["deleted_at"] = T0
    world.data.add(6, 7, [code(1)], 9)  # 지운 카테고리 7 의 자료
    tree = world.q.tree(direct_category_ids=[5, 7, 99, 6])
    assert direct_branches(tree) == {5: [4]}
    assert (tree["total_documents"], tree["shown_documents"]) == (1, 1)
    none = world.q.tree(direct_category_ids=[99])
    assert none["branches"] == [] and (none["total_documents"], none["shown_documents"]) == (0, 0)


def test_tree_direct_ignores_category_id_and_max_documents_and_dedups(world):
    tree = world.q.tree(direct_category_ids=[5, 5, 3], category_id=99, max_documents=1)
    assert direct_branches(tree) == {3: [1], 5: [4, 5]}
    assert world.ygg.direct_calls[-1] == ([3, 5], 12)  # 중복은 한 번, 기본 12


def test_tree_direct_clamps_max_per_category_and_keeps_limit_per_document(world):
    world.q.tree(direct_category_ids=[3], max_per_category=1000)
    assert world.ygg.direct_calls[-1][1] == 80
    world.q.tree(direct_category_ids=[3], max_per_category=-5)
    assert world.ygg.direct_calls[-1][1] == 1
    tree = world.q.tree(direct_category_ids=[3], limit_per_document=2)
    doc = tree["branches"][0]["documents"][0]
    assert doc["total_commits"] == 4 and len(doc["commits"]) == 2


def test_tree_without_direct_ids_is_unchanged(world):
    assert world.q.tree(direct_category_ids=None) == world.q.tree()
    assert world.q.tree(category_id=1, direct_category_ids=None) == world.q.tree(category_id=1)
    assert not hasattr(world.ygg, "direct_calls")
