"""분류 뿌리(FR116)와 가져올 때 제목(FR117): 올리기 항목 해석, 뿌리 강제, 뿌리 밖으로 가는 동작 판정 (순수).

결정 사항:
- 뿌리 글은 ` > ` 로 이은 이름들이다. `>` 로 나눠 이름마다 앞뒤 공백을 자르고, 이름은 카테고리 이름 규칙
  (`sanitize_category_name`: 표시 문자 제거, 1~30자)을 그대로 따른다. 빈 단계·너무 긴 이름·최대 깊이 초과는 거절한다.
- 이름 비교는 카테고리와 같다(모든 공백 제거, 대소문자 무시).
- 뿌리 강제: 고른 번호가 뿌리 아래(자신 포함)가 아니면 뿌리. 새 경로가 뿌리 이름들로 시작하지 않으면 앞에 붙이고
  최대 깊이로 뒤를 자른다. 뿌리가 이미 최대 깊이면 뿌리 그대로.
- 재정리 합치기: 합쳐지는 쪽 자료의 뿌리(살아 있는 것)마다 합칠 대상이 그 뿌리 아래여야 하고, 뿌리인 카테고리 자체를 합쳐 없애지 않는다.
"""
from __future__ import annotations

import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from app.domain.ai_output import MAX_TITLE_LEN, sanitize_category_name
from app.domain.category_path import name_key

SEPARATOR = " > "


class InvalidCategoryRoot(ValueError):
    def __init__(self, field: str) -> None:
        super().__init__(field)
        self.field = field


@dataclass(frozen=True)
class RootChoice:
    category_id: int | None  # 있으면 그 카테고리에 둔다
    new_path: tuple[str, ...]  # category_id 가 None 일 때 만들 경로(맨 위부터)


def format_path(names: Sequence[str]) -> str:
    return SEPARATOR.join(names)


def parse_category_root(raw: object, max_depth: int) -> tuple[str, ...]:
    """` > ` 로 이은 글을 이름 목록으로. 틀리면 InvalidCategoryRoot("category_root")."""
    if not isinstance(raw, str):
        raise InvalidCategoryRoot("category_root")
    names: list[str] = []
    for part in raw.split(">"):
        name = sanitize_category_name(part.strip())
        if name is None:
            raise InvalidCategoryRoot("category_root")
        names.append(name)
    if not 1 <= len(names) <= max(max_depth, 1):
        raise InvalidCategoryRoot("category_root")
    return tuple(names)


def parse_import_title(raw: object) -> str:
    """제어 문자를 빼고 앞뒤 공백을 자른다. 비었거나 120자를 넘으면 InvalidCategoryRoot("title")."""
    if not isinstance(raw, str):
        raise InvalidCategoryRoot("title")
    text = "".join(ch for ch in raw if unicodedata.category(ch) != "Cc").strip()
    if not text or len(text) > MAX_TITLE_LEN:
        raise InvalidCategoryRoot("title")
    return text


def subtree_ids(root_id: int, nodes: Iterable[tuple[int, int | None]]) -> set[int]:
    """nodes: (번호, 부모 번호). 뿌리와 그 아래 전부."""
    children: dict[int | None, list[int]] = {}
    for cid, parent in nodes:
        children.setdefault(parent, []).append(cid)
    out = {root_id}
    todo = [root_id]
    while todo:
        for child in children.get(todo.pop(), ()):
            if child not in out:
                out.add(child)
                todo.append(child)
    return out


def _starts_with(path: Sequence[str], prefix: Sequence[str]) -> bool:
    return len(path) >= len(prefix) and all(name_key(a) == name_key(b) for a, b in zip(path, prefix))


def enforce_root(category_id: int | None, new_path: Sequence[str], *, root_id: int, root_path: Sequence[str],
                 subtree: set[int], max_depth: int) -> RootChoice:
    """모델이 고른 자리를 뿌리 안으로 되돌린다. 모델의 답은 믿지 않고 서버가 강제한다."""
    if category_id is not None:
        return RootChoice(category_id if category_id in subtree else root_id, ())
    path = tuple(new_path)
    if not path:
        return RootChoice(root_id, ())
    if not _starts_with(path, root_path):
        path = (*root_path, *path)[: max(max_depth, 0)]
    if len(path) <= len(root_path):
        return RootChoice(root_id, ())  # 뿌리 그대로(뿌리가 이미 최대 깊이이거나 경로가 뿌리와 같다)
    return RootChoice(None, path)


def stays_in_roots(target: int, roots: Iterable[int], parents: Mapping[int, int | None]) -> bool:
    """target 이 살아 있는 뿌리마다 그 아래(자신 포함)인가. parents: 살아 있는 카테고리의 번호 -> 부모 번호.

    살아 있지 않은 뿌리(지워졌거나 합쳐짐)는 "뿌리가 없는 것"이라 제한하지 않는다.
    """
    live = [r for r in roots if r in parents]
    if not live:
        return True
    nodes = list(parents.items())
    return all(target in subtree_ids(r, nodes) for r in live)


def merge_stays_in_root(*, src: int, into: int, doc_roots: set[int], roots_in_use: set[int],
                        parents: Mapping[int, int | None]) -> bool:
    """src 의 자료를 into 로 합쳐도 뿌리 안에 머무는가. 뿌리인 카테고리 자체를 합쳐 없애는 것도 막는다."""
    if src in roots_in_use and src in parents:
        return False  # 뿌리인 카테고리를 합쳐 없애면 뿌리가 사라진다
    return stays_in_roots(into, doc_roots, parents)
