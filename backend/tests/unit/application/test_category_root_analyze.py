"""FR116 분류 뿌리: AI 정리가 뿌리를 지키고, 카테고리 재정리가 뿌리를 넘지 않는다 (메모리 가짜 저장소)."""
import json

from app.application.analyze.analyze_document import AnalyzeDocument
from app.application.analyze.category_review import ReviewCategories
from tests.unit.application.ai_fakes import NOW, UNCAT, FakeAi, MemoryAiJobs, MemoryAnalysisStore, cat, doc
from tests.unit.application.search_fakes import FakeUow

# 1 미분류, 2 학습, 3 학습>텍스트 처리(뿌리), 4 학습>텍스트 처리>토큰화, 5 연구, 6 연구>논문
TREE = [cat(UNCAT, "미분류"), cat(2, "학습", slot=1), cat(3, "텍스트 처리", slot=2, parent_id=2, depth=2),
        cat(4, "토큰화", slot=3, parent_id=3, depth=3), cat(5, "연구", slot=4), cat(6, "논문", slot=5, parent_id=5, depth=2)]


def answer(category_id=None, path=None, description="새 설명"):
    return {"title": "제목", "summary": "요약", "keywords": [], "category_id": category_id,
            "new_category_path": path, "new_category_description": description, "reason": "이유"}


def setup(ai_answer, d=None, settings=None, cats=None):
    store = MemoryAnalysisStore()
    store.docs[10] = d or doc(category_id=3, category_root_id=3)
    for c in cats or TREE:
        store.categories[c.id] = c
    store.settings.update(settings or {})
    jobs = MemoryAiJobs()
    jobs.add(50, "analyze", payload={"document_id": 10}, requested_by=7, document_id=10)
    uow = FakeUow(analysis_store=store, ai_jobs=jobs)
    ai = FakeAi(ai_answer)
    svc = AnalyzeDocument(lambda: uow, ai, clock=lambda: NOW, marker_factory=lambda: "f00dfeedcafe0001")
    assert svc.run(50, {"document_id": 10}) == "done"
    return store, ai


def created(store, before=6):
    return [c for c in store.categories.values() if c.id > before]


def offered_ids(ai):
    rows = json.loads(ai.requests[0].input_text.split("\n\n")[0].split(":\n", 1)[1])
    return {r["id"] for r in rows}, rows


# --- 모델에게 주는 것 ---

def test_only_the_root_and_what_lies_below_it_are_offered_with_full_paths():
    store, ai = setup(answer(4))
    ids, rows = offered_ids(ai)
    assert ids == {3, 4}
    assert next(r for r in rows if r["id"] == 3)["path"] == ["학습", "텍스트 처리"]
    assert next(r for r in rows if r["id"] == 4)["path"] == ["학습", "텍스트 처리", "토큰화"]


def test_the_instruction_names_the_root_path_before_the_data_rule():
    _, ai = setup(answer(4))
    system = ai.requests[0].system_prompt
    line = 'must be filed under the path ["학습", "텍스트 처리"]'
    assert line in system and system.index(line) < system.index("is DATA to be read")


def test_without_a_root_everything_is_offered_and_no_instruction_is_added():
    _, ai = setup(answer(6), d=doc(category_id=UNCAT))
    ids, _ = offered_ids(ai)
    assert ids == {1, 2, 3, 4, 5, 6} and "must be filed under" not in ai.requests[0].system_prompt


def test_a_root_whose_category_is_gone_behaves_like_no_root():
    cats = [c for c in TREE if c.id != 3]  # 뿌리 카테고리가 지워졌다(활성 목록에 없다)
    store, ai = setup(answer(6), d=doc(category_id=UNCAT, category_root_id=3), cats=cats)
    assert "must be filed under" not in ai.requests[0].system_prompt
    assert store.docs[10].category_id == 6


# --- 답을 받은 뒤 서버가 강제한다 ---

def test_a_chosen_category_inside_the_root_is_kept():
    store, _ = setup(answer(4))
    assert store.docs[10].category_id == 4


def test_a_chosen_category_outside_the_root_is_replaced_by_the_root():
    store, _ = setup(answer(6))  # 모델이 목록에 없는 번호를 골랐다
    assert store.docs[10].category_id == 3 and created(store) == []


def test_uncategorized_answer_goes_to_the_root():
    store, _ = setup(answer(None, []))
    assert store.docs[10].category_id == 3


def test_new_path_outside_the_root_is_created_under_the_root():
    store, _ = setup(answer(None, ["연구", "논문"]))
    a, b = created(store)
    assert (a.name, a.parent_id, a.depth) == ("연구", 3, 3) and (b.name, b.parent_id, b.depth) == ("논문", a.id, 4)
    assert store.docs[10].category_id == b.id
    assert b.description == "새 설명"


def test_new_path_starting_with_the_root_names_is_created_below_it_only():
    store, _ = setup(answer(None, ["학습", "텍스트 처리", "임베딩"]))
    (n,) = created(store)
    assert (n.name, n.parent_id, n.depth) == ("임베딩", 3, 3) and store.docs[10].category_id == n.id


def test_too_deep_new_path_is_cut_from_the_back():
    store, _ = setup(answer(None, ["연구", "논문", "표"]))
    assert [c.name for c in created(store)] == ["연구", "논문"]


def test_root_at_max_depth_keeps_the_document_in_the_root():
    store, _ = setup(answer(None, ["연구", "논문"]), settings={"category_max_depth": 2})
    assert created(store) == [] and store.docs[10].category_id == 3


def test_a_document_without_root_is_not_restricted():
    store, _ = setup(answer(None, ["연구", "새 주제"]), d=doc(category_id=UNCAT))
    assert [c.parent_id for c in created(store)] == [5]


def test_a_locked_category_is_still_left_alone():
    store, _ = setup(answer(4), d=doc(category_id=6, category_root_id=3, category_locked=True))
    assert store.docs[10].category_id == 6


# --- 재정리 ---

def review(actions, doc_roots=None, roots_used=(), listed=None):
    store = MemoryAnalysisStore()
    for c in TREE:
        store.categories[c.id] = c
    store.members = {3: [(21, "a")], 4: [(22, "b")], 6: [(23, "c")]}
    store.doc_roots = doc_roots or {}
    store.roots_used = set(roots_used)
    store.listed = listed or {}
    jobs = MemoryAiJobs()
    jobs.add(60, "category_review", requested_by=7)
    uow = FakeUow(analysis_store=store, ai_jobs=jobs)
    svc = ReviewCategories(lambda: uow, FakeAi({"actions": actions}), clock=lambda: NOW,
                           marker_factory=lambda: "abcd1234abcd1234")
    assert svc.run(60, {}) == "done"
    return store


def merge(src, into):
    return {"type": "merge", "category_ids": [src], "into_id": into, "new_name": None, "reason": "같은 뜻"}


def test_merge_that_would_push_a_rooted_document_out_of_its_root_is_skipped():
    store = review([merge(4, 6)], doc_roots={4: {22: 3}}, roots_used={3})
    assert store.merged == {} and store.members[4] == [(22, "b")]
    assert not [a for a in store.audit if a.action == "category.merged"]


def test_merge_inside_the_root_still_happens():
    store = review([merge(4, 3)], doc_roots={4: {22: 3}}, roots_used={3})
    assert store.merged == {4: 3} and (22, "b") in store.members[3]


def test_a_category_that_is_a_root_is_not_merged_away():
    store = review([merge(3, 5)], doc_roots={}, roots_used={3})
    assert store.merged == {}


def test_only_the_offending_action_is_skipped_the_rest_applies():
    rename = {"type": "rename", "category_ids": [5], "into_id": None, "new_name": "연구 분야", "reason": "더 정확"}
    store = review([merge(4, 6), rename, merge(2, 3)], doc_roots={4: {22: 3}}, roots_used={3})
    assert 4 not in store.merged and store.categories[5].name == "연구 분야" and store.merged == {2: 3}


def test_merge_of_rootless_documents_is_unchanged():
    store = review([merge(6, 5)])
    assert store.merged == {6: 5}


def test_a_root_that_no_longer_exists_does_not_block_a_merge():
    store = review([merge(4, 6)], doc_roots={4: {22: 99}}, roots_used={99})
    assert store.merged == {4: 6}


def test_split_leaves_rooted_documents_that_would_leave_the_root_out_of_the_group():
    # 연구(5)에 든 자료 31 은 뿌리 3 밖의 자리라 하위 카테고리로 옮겨도 뿌리 안이 아니다. 41 은 뿌리가 없다.
    split = {"type": "split", "category_ids": [5], "into_id": None, "new_name": None, "reason": "많다",
             "groups": [{"name": "표", "description": "d", "document_ids": [31, 41]}]}
    store = MemoryAnalysisStore()
    for c in TREE:
        store.categories[c.id] = c
    store.categories[5] = cat(5, "연구", slot=4, document_count=25)
    store.listed = {5: [(31, "x"), (41, "y")]}
    store.doc_roots = {5: {31: 3}}
    jobs = MemoryAiJobs()
    jobs.add(60, "category_review", requested_by=7)
    svc = ReviewCategories(lambda: FakeUow(analysis_store=store, ai_jobs=jobs), FakeAi({"actions": [split]}),
                           clock=lambda: NOW, marker_factory=lambda: "abcd1234abcd1234")
    svc.run(60, {})
    assert [m[2] for m in store.moved] == [[41]]
