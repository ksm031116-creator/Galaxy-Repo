"""카테고리 경로 만들기: 위에서부터 따라가며 있는 노드는 다시 쓰고 없는 노드는 만든다.

AI 정리가 `new_category_path` 로 새 경로를 만들 때와, 소유자가 올리기·고치기에서 분류 뿌리를 정할 때(FR116)
같은 코드를 쓴다. 그래야 색·자리 번호·저장된 중심·설명 규칙이 같다. 부르는 쪽이 한 묶음(`with uow:`) 안에서 부른다.
"""
from app.application.ports.analysis_store import CategoryInfo
from app.domain.category_path import resolve_path
from app.domain.galaxy_hierarchy import next_center
from app.domain.galaxy_layout import category_center

COLOR_COUNT = 10  # 화면 팔레트가 10색이다(color_index % 10). 0부터 센다
SLOT_RETRIES = 5

Created = tuple[int, str, str, int | None, int]  # (번호, 이름, 설명, 부모, 깊이)


def category_center_of(c: CategoryInfo | None):
    """저장된 중심. 없으면 자리 번호로 계산한다."""
    if c is None:
        return category_center(0)
    if c.center is not None:
        return c.center
    return category_center(c.slot_index or 0)


def ensure_category_path(store, path, uncategorized: int | None, max_depth: int,
                         last_description: str = "") -> tuple[int | None, list[Created]]:
    """(맨 아래 노드 번호, 새로 만든 노드 목록). 이름 비교는 대소문자·띄어쓰기 무시, 지워진 것은 쓰지 않는다.

    새 노드: 부모 아래 깊이, 다음 자리 번호, 부모 둘레의 다음 자리(계층 배치, FR118)의 저장된 중심, 부모의 색(맨 위 조상의 색).
    기존 카테고리의 중심은 다시 계산하지 않는다(넘치면 "다시 배치"에서 정리된다). "미분류" 아래에는 만들지 않는다.
    """
    store.lock_categories()
    categories = {c.id: c for c in store.active_categories(with_stats=True)}
    counts = {c.id: c.document_count for c in categories.values()}
    parents = {c.id: c.parent_id for c in categories.values()}
    nodes = [(c.id, c.parent_id, c.name) for c in categories.values()]
    resolution = resolve_path(path, nodes, [uncategorized] if uncategorized is not None else [])
    parent_id = resolution.parent_id
    created: list[Created] = []
    for i, name in enumerate(resolution.to_create):
        parent = categories.get(parent_id) if parent_id is not None else None
        depth = (parent.depth if parent else 0) + 1
        if depth > max_depth:
            break
        description = last_description if i == len(resolution.to_create) - 1 else ""
        new_id = None
        for _ in range(SLOT_RETRIES):
            slot = store.next_slot_index()
            center = next_center(counts, uncategorized, parents, parent_id, category_center_of(parent))
            color = (slot - 1) % COLOR_COUNT if parent is None else parent.color_index or 0
            new_id = store.create_category(name, description or None, slot, center, color, parent_id, depth)
            if new_id is not None:  # None이면 그 자리 번호가 이미 쓰였다
                break
        if new_id is None:
            raise RuntimeError("category slot allocation kept colliding")
        created.append((new_id, name, description, parent_id, depth))
        counts[new_id], parents[new_id] = 0, parent_id
        categories = {c.id: c for c in store.active_categories()}
        parent_id = new_id
    return parent_id, created
