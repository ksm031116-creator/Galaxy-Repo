"""AI 정리·자동 관리가 쓰는 저장 포트 (설계 §5.1 8~11, §5.3, §6.6, §10.3, §10.4).

`with uow:` 안에서 `uow.analysis_store`로 꺼낸다. 같은 묶음 안의 쓰기는 전부 되거나 전부 안 된다.
"""
from collections.abc import Mapping
from dataclasses import dataclass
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
    def mark_analyze_waiting(self, status_detail: str) -> int:
        """analyze 작업이 기다리는 자료(analyzing)를 waiting_ai로 바꾼다. 바뀐 수."""
        ...
    def add_version(self, document_id: int, snapshot: Mapping, changed_by_kind: str, changed_by: int | None,
                    change_set_id: int | None) -> None: ...

    # 카테고리
    def active_categories(self, with_stats: bool = False) -> list[CategoryInfo]: ...
    def lock_categories(self) -> None: ...
    def next_slot_index(self) -> int: ...
    def create_category(self, name: str, description: str | None, slot_index: int, center: Point,
                        color_index: int) -> int: ...
    def rename_category(self, category_id: int, name: str) -> None: ...
    def mark_merged(self, category_id: int, into_id: int) -> None: ...
    def move_category_documents(self, from_id: int, to_id: int) -> list[tuple[int, str | None]]:
        """잠기지 않은 자료만 옮기고 row_version을 올린다. 옮긴 (번호, 제목) 목록."""
        ...
    def count_locked_documents(self, category_id: int) -> int: ...

    # 별 자리
    def star_exists(self, document_id: int) -> bool: ...
    def insert_star(self, document_id: int, position: Point) -> bool: ...

    # 기록
    def create_change_set(self, kind: str, actor_kind: str, requested_by: int | None, job_id: int | None,
                          summary: str) -> int: ...
    def add_change_item(self, change_set_id: int, target_type: str, target_id: int, field: str,
                        before: object, after: object) -> None: ...
    def record_usage(self, job_id: int | None, account_id: int | None, purpose: str, model: str | None,
                     input_tokens: int, output_tokens: int, duration_ms: int, estimated: bool) -> None: ...
    def append_audit(self, entry: AuditEntry) -> None: ...
    def account_login(self, account_id: int | None) -> str | None: ...

    # 설정(app_settings)
    def get_setting(self, key: str, default: object = None) -> object: ...
    def set_setting(self, key: str, value: object) -> None: ...
    def delete_setting(self, key: str) -> None: ...
    def increment_counter(self, key: str) -> int: ...
