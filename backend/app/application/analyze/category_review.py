"""`category_review` 작업: 카테고리 합치기·이름 고치기·나누기 (FR17, 설계 §5.3).

- 나누기: 자료가 20건보다 많이 든 카테고리(그 아래에 더 만들 깊이가 남은 것)에만 제안을 받는다. 제안한 하위 카테고리를
  (없으면) 그 밑에 만들고 잠기지 않은 자료를 옮긴다. 별 자리는 그대로, 하위 카테고리의 중심은 부모 가까이에 한 번 정해 저장한다.

- 카테고리 목록(이름, 설명, 자료 수, 대표 제목)을 자료로 보내고, 제안은 domain 검사를 통과한 것만 쓴다.
- 한 번의 점검은 AI 작업 묶음 하나다. 합쳐진 카테고리는 지우지 않고 merged_into_id만 적는다
  (그 중심은 흡수한 카테고리의 보조 중심으로 남는다). 잠긴 자료는 옮기지 않고, 남아 있으면 없애지 않는다.
- 별 자리(star_positions)는 건드리지 않는다. 색과 이름표만 새 카테고리를 따른다. 다시 색인하지 않는다.
결정 사항: 카테고리가 "미분류" 말고 2개 미만이면 Claude를 부르지 않고 끝낸다(토큰 절약).
"""
import secrets
from collections.abc import Callable, Mapping
from datetime import datetime

from app.application.analyze import prompts
from app.application.analyze.ai_lane import (
    DEFERRED,
    DONE,
    LANGUAGE_KEY,
    active_pause,
    defer_for_pause,
    handle_failure,
    load_context,
    record_usage,
)
from app.application.ports.ai_runner import CATEGORY_REVIEW, AiBadOutput, AiCallError, AiCallRequest, AiRunner
from app.application.ports.analysis_store import AuditEntry
from app.domain.ai_output import SPLIT_MIN_DOCUMENTS, InvalidAiOutput, validate_review
from app.domain.category_path import clamp_max_depth, name_key
from app.domain.category_root import merge_stays_in_root, stays_in_roots
from app.domain.galaxy_hierarchy import next_center
from app.domain.galaxy_layout import category_center


SPLIT_DOC_LIST_LIMIT = 80  # 나누기 제안에 보여 줄 자료 수(토큰을 아낀다)


class ReviewCategories:
    def __init__(
        self,
        uow_factory: Callable[[], object],
        ai: AiRunner,
        clock: Callable[[], datetime],
        marker_factory: Callable[[], str] = lambda: secrets.token_hex(8),
    ) -> None:
        self._uow_factory = uow_factory
        self._ai = ai
        self._clock = clock
        self._marker = marker_factory

    def run(self, job_id: int, payload: Mapping) -> str:
        now = self._clock()
        with self._uow_factory() as uow:
            ctx = load_context(uow, job_id, payload)
            store = uow.analysis_store
            pause = active_pause(store, now)
            if pause:
                defer_for_pause(uow, ctx, pause[0], pause[1], f"{pause[1]}: AI lane paused")
                return DEFERRED
            categories = store.active_categories(with_stats=True)
            language = prompts.language_name(store.get_setting(LANGUAGE_KEY, "ko"))
            max_depth = clamp_max_depth(store.get_setting("category_max_depth"))
            splittable_docs = {
                c.id: store.list_category_documents(c.id, SPLIT_DOC_LIST_LIMIT)
                for c in categories
                if not c.is_uncategorized and c.document_count > SPLIT_MIN_DOCUMENTS and c.depth < max_depth}
        uncategorized = next((c.id for c in categories if c.is_uncategorized), None)
        if sum(1 for c in categories if not c.is_uncategorized) < 2:
            return DONE

        token = self._marker()
        request = AiCallRequest(CATEGORY_REVIEW, prompts.review_system_prompt(language, token),
                                prompts.review_input(categories, token, splittable_docs), prompts.REVIEW_SCHEMA)
        try:
            result = self._ai.run(request)
        except AiCallError as err:
            record_usage(self._uow_factory, ctx, CATEGORY_REVIEW, err.usage, err.model, at=self._clock())
            return handle_failure(self._uow_factory, self._clock, ctx, err)
        record_usage(self._uow_factory, ctx, CATEGORY_REVIEW, result.usage, result.model, result.duration_ms,
                     at=self._clock())
        splittable = {cid: frozenset(i for i, _ in docs) for cid, docs in splittable_docs.items() if docs}
        try:
            actions = validate_review(result.data, {c.id: c.name for c in categories}, uncategorized, splittable)
        except InvalidAiOutput as exc:
            return handle_failure(self._uow_factory, self._clock, ctx, AiBadOutput(str(exc)))
        if actions:
            self._apply(ctx, actions, max_depth)
        return DONE

    def _apply(self, ctx, actions, max_depth: int = 1) -> None:
        with self._uow_factory() as uow:
            store = uow.analysis_store
            store.lock_categories()
            current = {c.id: c for c in store.active_categories()}
            # 분류 뿌리(FR116): 뿌리가 있는 자료를 그 뿌리 밖으로 보내는 동작만 건너뛴다. 살아 있는 카테고리만 뿌리로 친다.
            parents = {cid: c.parent_id for cid, c in current.items()}
            roots_in_use = store.category_roots_in_use()
            login = store.account_login(ctx.requested_by)
            change_set: int | None = None

            def change_set_id() -> int:
                nonlocal change_set
                if change_set is None:
                    change_set = store.create_change_set("category_review", "ai", ctx.requested_by, ctx.job_id,
                                                         "category.reviewed")
                return change_set

            for action in actions:
                if action.type == "merge":
                    if action.into_id not in current:
                        continue
                    for src in action.category_ids:
                        if src not in current:
                            continue
                        if not merge_stays_in_root(src=src, into=action.into_id,
                                                   doc_roots=set(store.document_roots_in(src).values()),
                                                   roots_in_use=roots_in_use, parents=parents):
                            continue  # 합치면 뿌리가 있는 자료가 뿌리 밖으로 가거나 뿌리가 사라진다
                        cs = change_set_id()
                        moved = store.move_category_documents(src, action.into_id)
                        for doc_id, _title in moved:
                            store.add_change_item(cs, "document", doc_id, "category_id", src, action.into_id)
                        kept = store.count_locked_documents(src)
                        if kept == 0:
                            store.mark_merged(src, action.into_id)
                            store.add_change_item(cs, "category", src, "merged_into_id", None, action.into_id)
                            source_name = current.pop(src).name
                        else:
                            source_name = current[src].name
                        store.append_audit(AuditEntry(
                            "ai", ctx.requested_by, login, login, "category.merged", "category", src, source_name,
                            {"into_id": action.into_id, "moved_document_ids": [m[0] for m in moved],
                             "kept_locked": kept, "reason": action.reason}, cs))
                elif action.type == "split":
                    self._split(store, ctx, login, action, current, max_depth, change_set_id, parents)
                elif action.type == "rename":
                    cid = action.category_ids[0]
                    if cid not in current or current[cid].name == action.new_name:
                        continue
                    cs = change_set_id()
                    before = current[cid].name
                    store.rename_category(cid, action.new_name)
                    store.add_change_item(cs, "category", cid, "name", before, action.new_name)
                    store.append_audit(AuditEntry(
                        "ai", ctx.requested_by, login, login, "category.renamed", "category", cid, action.new_name,
                        {"before": before, "after": action.new_name, "reason": action.reason}, cs))

    def _split(self, store, ctx, login, action, current, max_depth: int, change_set_id, parents=None) -> None:
        """한 카테고리를 하위 카테고리로 나눈다. 잠긴 자료는 건드리지 않고, 별은 움직이지 않는다."""
        src = current.get(action.category_ids[0])
        if src is None or src.depth >= max_depth:
            return
        cs = change_set_id()
        children = {name_key(c.name): c for c in current.values() if c.parent_id == src.id}
        moved_all: list[int] = []
        created: list[int] = []
        roots = store.document_roots_in(src.id)  # 뿌리가 있는 자료 -> 뿌리(FR116)
        # 새 하위 카테고리는 src 둘레의 다음 자리(계층 배치, FR118). 기존 중심은 다시 계산하지 않는다
        stats = store.active_categories(with_stats=True)
        counts = {c.id: c.document_count for c in stats}
        tree = {c.id: c.parent_id for c in stats}
        unc = next((c.id for c in stats if c.is_uncategorized), None)
        for group in action.groups:
            child = children.get(name_key(group.name))
            # 새 하위 카테고리는 src 바로 아래에 생기므로, 뿌리 안인지는 src 로 가늠한다
            target = child.id if child is not None else src.id
            ids = [i for i in group.document_ids if i not in roots or stays_in_roots(target, [roots[i]], parents or {})]
            if not ids:
                continue
            if child is None:
                slot = store.next_slot_index()
                depth = src.depth + 1
                new_id = store.create_category(
                    group.name, group.description or None, slot,
                    next_center(counts, unc, tree, src.id, src.center or category_center(src.slot_index or 0)),
                    src.color_index or 0, src.id, depth)
                if new_id is None:  # 자리 번호가 겹쳤다. 이 묶음만 건너뛴다
                    continue
                created.append(new_id)
                counts[new_id], tree[new_id] = 0, src.id
                store.add_change_item(cs, "category", new_id, "created", None,
                                      {"name": group.name, "parent_id": src.id, "depth": depth})
                to_id = new_id
            else:
                to_id = child.id
            moved = store.move_documents(ids, src.id, to_id)
            for doc_id, _title in moved:
                store.add_change_item(cs, "document", doc_id, "category_id", src.id, to_id)
            moved_all += [m[0] for m in moved]
        for c in store.active_categories():
            current[c.id] = c
        store.append_audit(AuditEntry(
            "ai", ctx.requested_by, login, login, "category.split", "category", src.id, src.name,
            {"created_ids": created, "moved_document_ids": moved_all, "reason": action.reason}, cs))
