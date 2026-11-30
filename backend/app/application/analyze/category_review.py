"""`category_review` 작업: 카테고리 합치기·이름 고치기 (FR17, 설계 §5.3).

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
from app.domain.ai_output import InvalidAiOutput, validate_review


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
        uncategorized = next((c.id for c in categories if c.is_uncategorized), None)
        if sum(1 for c in categories if not c.is_uncategorized) < 2:
            return DONE

        token = self._marker()
        request = AiCallRequest(CATEGORY_REVIEW, prompts.review_system_prompt(language, token),
                                prompts.review_input(categories, token), prompts.REVIEW_SCHEMA)
        try:
            result = self._ai.run(request)
        except AiCallError as err:
            record_usage(self._uow_factory, ctx, CATEGORY_REVIEW, err.usage, err.model)
            return handle_failure(self._uow_factory, self._clock, ctx, err)
        record_usage(self._uow_factory, ctx, CATEGORY_REVIEW, result.usage, result.model, result.duration_ms)
        try:
            actions = validate_review(result.data, {c.id: c.name for c in categories}, uncategorized)
        except InvalidAiOutput as exc:
            return handle_failure(self._uow_factory, self._clock, ctx, AiBadOutput(str(exc)))
        if actions:
            self._apply(ctx, actions)
        return DONE

    def _apply(self, ctx, actions) -> None:
        with self._uow_factory() as uow:
            store = uow.analysis_store
            store.lock_categories()
            current = {c.id: c for c in store.active_categories()}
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
