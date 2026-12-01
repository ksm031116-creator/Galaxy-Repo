"""AI 정리·자동 관리가 쓰는 저장 포트 (설계 §5.1 8~11, §5.3, §6.6, §10.3, §10.4).

`with uow:` 안에서 `uow.analysis_store`로 꺼낸다. 같은 묶음 안의 쓰기는 전부 되거나 전부 안 된다.
"""
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

Point = tuple[float, float, float]


@dataclass(frozen=True)
class AnalysisDocument:
    id: int
    kind: str
    original_name: str | None
    title: str | None
    summary: str | None
    keywords: tuple[str, ...]
    category_id: int | None
    category_reason: str | None
    title_locked: bool
    summary_locked: bool
    category_locked: bool
    status: str
    status_detail: str | None
    partial_summary: bool
    row_version: int
    deleted: bool
    markdown: str | None  # 변환된 글이 없으면 None
    embedding: tuple[float, ...] | None
    uploaded_by: int | None
    category_root_id: int | None = None  # 소유자가 정한 분류 뿌리(FR116). 살아 있는지는 부르는 쪽이 본다


@dataclass(frozen=True)
class CategoryInfo:
    id: int
    name: str
    description: str | None
    slot_index: int | None
    center: Point | None
    color_index: int | None
    is_uncategorized: bool
    document_count: int = 0
    sample_titles: tuple[str, ...] = ()
    parent_id: int | None = None
    depth: int = 1


@dataclass(frozen=True)
class AuditEntry:
    actor_kind: str  # user | ai | system
    actor_account_id: int | None
    actor_login_id: str | None
    on_behalf_of: str | None
    action: str
    target_type: str | None
    target_id: int | None
    target_title: str | None
    detail: Mapping
    change_set_id: int | None = None


class AnalysisStore(Protocol):
    # 자료
    def load_document(self, document_id: int, for_update: bool = False) -> AnalysisDocument | None: ...
    def write_analysis(self, document_id: int, changes: Mapping[str, object], status: str,
                       status_detail: str | None) -> int:
        """바뀐 칸과 상태를 쓰고 row_version을 1 올린다. 새 row_version을 돌려준다."""
        ...
    def set_status(self, document_id: int, status: str, status_detail: str | None) -> None: ...
    def add_version(self, document_id: int, snapshot: Mapping, changed_by_kind: str, changed_by: int | None,
                    change_set_id: int | None) -> None: ...

    # 카테고리
    def active_categories(self, with_stats: bool = False) -> list[CategoryInfo]: ...
    def lock_categories(self) -> None: ...
    def next_slot_index(self) -> int: ...
    def create_category(self, name: str, description: str | None, slot_index: int, center: Point,
                        color_index: int, parent_id: int | None = None, depth: int = 1) -> int | None:
        """자리 번호가 이미 쓰였으면 None(부르는 쪽이 다음 번호로 다시 한다)."""
        ...
    def rename_category(self, category_id: int, name: str) -> None: ...
    def mark_merged(self, category_id: int, into_id: int) -> None: ...
    def move_category_documents(self, from_id: int, to_id: int) -> list[tuple[int, str | None]]:
        """잠기지 않은 자료만 옮기고 row_version을 올린다. 옮긴 (번호, 제목) 목록."""
        ...
    def count_locked_documents(self, category_id: int) -> int: ...
    def document_roots_in(self, category_id: int) -> dict[int, int]:
        """그 카테고리에 바로 든, 잠기지 않은 자료 중 분류 뿌리가 있는 것의 {자료 번호: 뿌리 번호}(FR116)."""
        ...
    def category_roots_in_use(self) -> set[int]:
        """어떤 자료(지워지지 않은)의 분류 뿌리로 쓰이는 카테고리 번호(FR116)."""
        ...
    def list_category_documents(self, category_id: int, limit: int) -> list[tuple[int, str]]:
        """그 카테고리에 바로 든, 잠기지 않은 자료의 (번호, 제목). 최근 것부터."""
        ...
    def move_documents(self, document_ids: list[int], from_id: int, to_id: int) -> list[tuple[int, str | None]]:
        """from_id에 든 잠기지 않은 자료만 to_id로 옮기고 row_version을 올린다. 별은 건드리지 않는다."""
        ...

    # 별 자리
    def star_exists(self, document_id: int) -> bool: ...
    def insert_star(self, document_id: int, position: Point) -> bool: ...
    def category_document_count(self, category_id: int) -> int:
        """그 카테고리에 바로 든(휴지통 아닌) 자료 수. 새 별의 퍼짐을 정할 때 쓴다(FR118)."""
        ...

    # 기록
    def create_change_set(self, kind: str, actor_kind: str, requested_by: int | None, job_id: int | None,
                          summary: str) -> int: ...
    def add_change_item(self, change_set_id: int, target_type: str, target_id: int, field: str,
                        before: object, after: object) -> None: ...
    def record_usage(self, job_id: int | None, account_id: int | None, purpose: str, model: str | None,
                     input_tokens: int, output_tokens: int, duration_ms: int, estimated: bool,
                     at: datetime | None = None) -> None: ...
    def append_audit(self, entry: AuditEntry) -> None: ...
    def account_login(self, account_id: int | None) -> str | None: ...

    # 설정(app_settings)
    def get_setting(self, key: str, default: object = None) -> object: ...
    def set_setting(self, key: str, value: object) -> None: ...
    def delete_setting(self, key: str) -> None: ...
    def increment_counter(self, key: str) -> int: ...
