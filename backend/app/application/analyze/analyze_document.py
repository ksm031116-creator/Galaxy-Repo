"""`analyze` 작업: AI 요약·분류 (FR10, FR11, FR14, AI08, 설계 §5.1 8~11, §6.2, §6.5, §6.6).

순서(§6.6): 짧게 읽기 -> 묶음 밖에서 Claude -> 다시 읽고 잠가서(FOR UPDATE) 쓰기.
쓰는 묶음 하나에: 잠긴 칸 건너뛰기, 새 카테고리(한 단계, is_new, 자리 번호, 저장된 중심, 색 번호),
버전, AI 작업 묶음과 항목, 처음 별 자리, 변경 로그(actor ai, 요청한 사람), 점검 계수기 +1,
reindex(meta) 넣기, 마지막 상태(final_status). row_version은 쓰기마다 1 오른다.

결정 사항:
- 변환 실패 판단: analyze 작업의 payload `convert_failed`(변환 줄이 적는다). 없으면 변환된 글이 없거나
  status_detail이 "convert."로 시작할 때 변환 실패로 본다.
- 색 번호 = (자리 번호 - 1) % 10 (0~9). 화면 팔레트 10색과 같다.
- 자리 번호가 그사이 다른 곳에서 쓰였으면(겹칠 수 없음) 다음 번호로 다시 해 본다(최대 5번).
- "미분류"의 별은 자리 0(원점) 둘레에 놓는다.
- 버전에는 고치기 전의 제목·요약·핵심 단어·카테고리·분류 이유를 넣는다(본문은 AI가 바꾸지 않으므로 뺀다).
"""
import secrets
from collections.abc import Callable, Mapping
from datetime import datetime

from app.application.analyze import prompts
from app.application.analyze.ai_lane import (
    DEFERRED,
    DONE,
    LANGUAGE_KEY,
    SKIPPED,
    JobContext,
    active_pause,
    defer_for_pause,
    handle_failure,
    load_context,
    record_usage,
)
from app.application.ports.ai_jobs import PRIORITY_REINDEX
from app.application.ports.ai_runner import ANALYZE, AiBadOutput, AiCallError, AiCallRequest, AiRunner
from app.application.ports.analysis_store import AnalysisDocument, AuditEntry, CategoryInfo
from app.domain.ai_output import InvalidAiOutput, validate_analysis
from app.domain.document_status import DocumentStatus, final_status
from app.domain.galaxy_layout import category_center, star_position
from app.domain.versions import snapshot_of

MAX_INPUT_CHARS = 20_000
MAX_CATEGORY_DEPTH = 1
COLOR_COUNT = 10  # 화면 팔레트가 10색이다(color_index % 10). 0부터 센다
SLOT_RETRIES = 5
REVIEW_COUNTER_KEY = "docs_since_review"


def _convert_failed(d: AnalysisDocument, payload=None) -> bool:
    if payload and isinstance(payload.get("convert_failed"), bool):
        return payload["convert_failed"]
    return d.markdown is None or (d.status_detail or "").startswith("convert.")


def _center(c: CategoryInfo | None):
    if c is None:
        return category_center(0)
    if c.center is not None:
        return c.center
    return category_center(c.slot_index or 0)


def _name_key(name: str) -> str:
    return "".join(name.split()).casefold()


class AnalyzeDocument:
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

    # --- 바깥에서 부르는 곳 ---

    def run(self, job_id: int, payload: Mapping) -> str:
        now = self._clock()
        with self._uow_factory() as uow:
            ctx = load_context(uow, job_id, payload)
            store = uow.analysis_store
            d = store.load_document(ctx.document_id) if ctx.document_id is not None else None
            if d is None or d.deleted:
                return SKIPPED
            pause = active_pause(store, now)
            if pause:
                until, reason = pause
                defer_for_pause(uow, ctx, until, reason, f"{reason}: AI lane paused")
                self._mark_waiting(store, d.id, reason)
                return DEFERRED
            if d.status == DocumentStatus.WAITING_AI:
                store.set_status(d.id, DocumentStatus.ANALYZING.value, None)
            categories = store.active_categories()
            language = prompts.language_name(store.get_setting(LANGUAGE_KEY, "ko"))

        request = self._request(d, categories, language)
        try:
            result = self._ai.run(request)
        except AiCallError as err:
            record_usage(self._uow_factory, ctx, ANALYZE, err.usage, err.model)
            return self._fail(ctx, d, err)
        record_usage(self._uow_factory, ctx, ANALYZE, result.usage, result.model, result.duration_ms)

        uncategorized = next((c.id for c in categories if c.is_uncategorized), None)
        try:
            analysis = validate_analysis(result.data, {c.id: c.name for c in categories}, uncategorized)
        except InvalidAiOutput as exc:
            return self._fail(ctx, d, AiBadOutput(str(exc)))
        truncated = len(d.markdown or "") > MAX_INPUT_CHARS
        return self._write(ctx, analysis, truncated, uncategorized)

    # --- 보내기 ---

    def _request(self, d: AnalysisDocument, categories, language: str) -> AiCallRequest:
        token = self._marker()
        text = (d.markdown or "")[:MAX_INPUT_CHARS]
        truncated = len(d.markdown or "") > MAX_INPUT_CHARS
        return AiCallRequest(
            purpose=ANALYZE,
            system_prompt=prompts.analyze_system_prompt(language, MAX_CATEGORY_DEPTH, token),
            input_text=prompts.analyze_input(d.original_name, d.kind, text, truncated,
                                             prompts.headings(d.markdown), categories, token),
            schema=prompts.ANALYZE_SCHEMA,
        )

    # --- 실패 ---

    def _mark_waiting(self, store, document_id: int, reason: str) -> None:
        store.set_status(document_id, DocumentStatus.WAITING_AI.value, reason)

    def _fail(self, ctx: JobContext, d: AnalysisDocument, err: AiCallError) -> str:
        convert_failed = _convert_failed(d, ctx.payload)

        def waiting(store, code):
            self._mark_waiting(store, d.id, code)

        def give_up(store, code):
            current = store.load_document(d.id)
            if current is None or current.deleted:
                return
            status = final_status(convert_failed=convert_failed, ai_failed=True)
            reason = ctx.payload.get("convert_reason") or current.status_detail
            store.set_status(d.id, status.value, reason if convert_failed else code)

        return handle_failure(self._uow_factory, self._clock, ctx, err, on_waiting=waiting, on_give_up=give_up)

    # --- 쓰기 (§6.6 3) ---

    def _write(self, ctx: JobContext, analysis, truncated: bool, uncategorized: int | None) -> str:
        with self._uow_factory() as uow:
            store = uow.analysis_store
            d = store.load_document(ctx.document_id, for_update=True)
            if d is None or d.deleted:
                return SKIPPED
            changes: dict[str, object] = {}
            skipped: list[str] = []
            created: tuple[int, str, str] | None = None

            if d.title_locked:
                skipped.append("title")
            elif analysis.title != d.title:
                changes["title"] = analysis.title
            if d.summary_locked:
                skipped.append("summary")
            elif analysis.summary != d.summary:
                changes["summary"] = analysis.summary
            if tuple(analysis.keywords) != tuple(d.keywords):
                changes["keywords"] = list(analysis.keywords)
            if truncated != d.partial_summary:
                changes["partial_summary"] = truncated

            categories = {c.id: c for c in store.active_categories()}
            if d.category_locked:
                skipped.append("category")
            else:
                target = analysis.category_id
                if analysis.new_category is not None:
                    target, created = self._ensure_category(store, analysis.new_category)
                    categories = {c.id: c for c in store.active_categories()} if created else categories
                if target not in categories:
                    target = uncategorized
                if target != d.category_id:
                    changes["category_id"] = target
                if analysis.reason != d.category_reason:
                    changes["category_reason"] = analysis.reason
                changes["category_by"] = "ai"

            convert_failed = _convert_failed(d, ctx.payload)
            status = final_status(convert_failed=convert_failed, ai_failed=False)
            detail = (ctx.payload.get("convert_reason") or d.status_detail) if convert_failed else None

            change_set = store.create_change_set("analyze", "ai", ctx.requested_by, ctx.job_id, "document.analyzed")
            before = {"title": d.title, "summary": d.summary, "keywords": list(d.keywords),
                      "category_id": d.category_id, "category_reason": d.category_reason}
            for field, after in changes.items():
                if field in before:
                    store.add_change_item(change_set, "document", d.id, field, before[field], after)
            if created:
                store.add_change_item(change_set, "category", created[0], "created", None,
                                      {"name": created[1], "description": created[2]})
            snapshot = {**snapshot_of({**before, "title_locked": d.title_locked, "summary_locked": d.summary_locked,
                                       "category_locked": d.category_locked}),
                        "category_reason": d.category_reason}  # 잠금까지 담아 두어야 옛 버전으로 되돌릴 때 함께 돌아온다
            store.add_version(d.id, snapshot, "ai", ctx.requested_by, change_set)
            store.write_analysis(d.id, changes, status.value, detail)

            final_category = changes.get("category_id", d.category_id) or uncategorized
            if not store.star_exists(d.id):
                center = _center(categories.get(final_category))
                store.insert_star(d.id, star_position(center, d.id, list(d.embedding) if d.embedding else None))

            login = store.account_login(ctx.requested_by)
            title = changes.get("title", d.title) or d.original_name
            if created:
                store.append_audit(AuditEntry(
                    "ai", ctx.requested_by, login, login, "category.created", "category", created[0], created[1],
                    {"description": created[2], "document_id": d.id}, change_set))
            store.append_audit(AuditEntry(
                "ai", ctx.requested_by, login, login, "document.analyzed", "document", d.id, title,
                {"changed": sorted(k for k in changes if k != "category_by"), "skipped_locked": skipped,
                 "category_id": final_category, "partial_summary": truncated, "job_id": ctx.job_id},
                change_set))
            store.increment_counter(REVIEW_COUNTER_KEY)
            uow.ai_jobs.enqueue("reindex", "ingest", {"document_id": d.id, "scope": "meta"},
                                priority=PRIORITY_REINDEX, requested_by=ctx.requested_by, document_id=d.id)
        return DONE

    def _ensure_category(self, store, new_category: tuple[str, str]) -> tuple[int, tuple[int, str, str] | None]:
        """같은 이름이 그사이 생겼으면 그것을 쓰고, 아니면 다음 자리에 만든다."""
        name, description = new_category
        store.lock_categories()
        for c in store.active_categories():
            if _name_key(c.name) == _name_key(name):
                return c.id, None
        for _ in range(SLOT_RETRIES):
            slot = store.next_slot_index()
            new_id = store.create_category(name, description or None, slot, category_center(slot),
                                           (slot - 1) % COLOR_COUNT)
            if new_id is not None:  # None이면 그 자리 번호가 이미 쓰였다
                return new_id, (new_id, name, description)
        raise RuntimeError("category slot allocation kept colliding")
