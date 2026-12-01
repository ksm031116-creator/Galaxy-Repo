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
from dataclasses import dataclass, replace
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
from app.application.categories.ensure_path import category_center_of as _center, ensure_category_path
from app.application.ports.ai_jobs import PRIORITY_REINDEX
from app.application.ports.ai_runner import ANALYZE, AiBadOutput, AiCallError, AiCallRequest, AiRunner
from app.application.ports.analysis_store import AnalysisDocument, AuditEntry, CategoryInfo
from app.domain import quota as quota_rules
from app.domain.ai_output import InvalidAiOutput, reason_copies_document, validate_analysis
from app.domain.category_path import clamp_max_depth
from app.domain.category_root import enforce_root, subtree_ids
from app.domain.document_status import DocumentStatus, final_status
from app.domain.galaxy_hierarchy import star_spread
from app.domain.galaxy_layout import star_position
from app.domain.versions import snapshot_of

MAX_INPUT_CHARS = 20_000
MAX_DEPTH_KEY = "category_max_depth"  # app_settings. 없으면 4단계(FR12)
REVIEW_COUNTER_KEY = "docs_since_review"


def _convert_failed(d: AnalysisDocument, payload=None) -> bool:
    if payload and isinstance(payload.get("convert_failed"), bool):
        return payload["convert_failed"]
    return d.markdown is None or (d.status_detail or "").startswith("convert.")


@dataclass(frozen=True)
class RootScope:
    """자료의 분류 뿌리(FR116): 번호, 맨 위부터의 이름, 뿌리와 그 아래 카테고리 번호."""
    id: int
    path: tuple[str, ...]
    subtree: frozenset[int]


def root_scope(d: AnalysisDocument, categories) -> RootScope | None:
    """뿌리가 있고 그 카테고리가 살아 있으면(지워졌거나 합쳐졌으면 목록에 없다) 범위, 아니면 None."""
    root_id = d.category_root_id
    live = {c.id: c for c in categories}
    if root_id is None or root_id not in live or live[root_id].is_uncategorized:
        return None
    path = prompts.category_paths(categories)[root_id]
    return RootScope(root_id, tuple(path), frozenset(subtree_ids(root_id, [(c.id, c.parent_id) for c in categories])))


def _name_key(name: str) -> str:
    return "".join(name.split()).casefold()


class AnalyzeDocument:
    def __init__(
        self,
        uow_factory: Callable[[], object],
        ai: AiRunner,
        clock: Callable[[], datetime],
        marker_factory: Callable[[], str] = lambda: secrets.token_hex(8),
        quota=None,  # QuotaService. 없으면 한도를 보지 않는다
    ) -> None:
        self._uow_factory = uow_factory
        self._ai = ai
        self._clock = clock
        self._marker = marker_factory
        self._quota = quota

    # --- 바깥에서 부르는 곳 ---

    def run(self, job_id: int, payload: Mapping) -> str:
        now = self._clock()
        with self._uow_factory() as uow:
            ctx = load_context(uow, job_id, payload)
            store = uow.analysis_store
            d = store.load_document(ctx.document_id) if ctx.document_id is not None else None
            if d is None or d.deleted:
                return SKIPPED
            if d.status == DocumentStatus.DONE and not ctx.payload.get("reanalyze"):
                return SKIPPED  # 기다리는 사이 소유자가 대신 정리했다
            pause = active_pause(store, now)
            if pause:
                until, reason = pause
                defer_for_pause(uow, ctx, until, reason, f"{reason}: AI lane paused")
                self._mark_waiting(store, d.id, reason)
                return DEFERRED
            per_request = None
            if self._quota is not None:
                decision = self._quota.check(uow, ctx.requested_by)
                if not decision.allowed:  # 횟수에 세지 않고 다음 자정(한국 시간) 뒤로 미룬다(AI05, AI07)
                    defer_for_pause(uow, ctx, self._quota.next_reset(), decision.reason,
                                    f"{decision.reason}: waiting for the member allowance")
                    self._mark_waiting(store, d.id, decision.reason)
                    return DEFERRED
                per_request = self._quota.per_request_limit(uow, ctx.requested_by)
            if d.status == DocumentStatus.WAITING_AI:
                store.set_status(d.id, DocumentStatus.ANALYZING.value, None)
            categories = store.active_categories()
            max_depth = clamp_max_depth(store.get_setting(MAX_DEPTH_KEY))
            language = prompts.language_name(store.get_setting(LANGUAGE_KEY, "ko"))

        scope = root_scope(d, categories)
        request, truncated = self._request(d, categories, language, max_depth, per_request, scope)
        try:
            result = self._ai.run(request)
        except AiCallError as err:
            record_usage(self._uow_factory, ctx, ANALYZE, err.usage, err.model, at=self._clock())
            return self._fail(ctx, d, err)
        record_usage(self._uow_factory, ctx, ANALYZE, result.usage, result.model, result.duration_ms,
                     at=self._clock())

        uncategorized = next((c.id for c in categories if c.is_uncategorized), None)
        try:
            analysis = validate_analysis(result.data, {c.id: c.name for c in categories}, uncategorized, max_depth)
        except InvalidAiOutput as exc:
            return self._fail(ctx, d, AiBadOutput(str(exc)))
        if scope is not None:  # 뿌리 안에 두는 것은 모델의 말이 아니라 서버가 강제한다(FR116)
            analysis = self._keep_in_root(analysis, scope, max_depth)
        if reason_copies_document(analysis.reason, d.markdown):  # 문서 안의 글을 옮겨 적은 이유는 쓰지 않는다
            analysis = replace(analysis, reason="")
        return self._write(ctx, analysis, truncated, uncategorized, max_depth)

    # --- 보내기 ---

    @staticmethod
    def _keep_in_root(analysis, scope: RootScope, max_depth: int):
        choice = enforce_root(analysis.category_id, analysis.new_path, root_id=scope.id, root_path=scope.path,
                              subtree=scope.subtree, max_depth=max_depth)
        description = analysis.new_category[1] if analysis.new_category else ""
        new_category = (choice.new_path[-1], description) if choice.new_path else None
        return replace(analysis, category_id=choice.category_id, new_path=choice.new_path, new_category=new_category)

    def _request(self, d: AnalysisDocument, categories, language: str, max_depth: int,
                 per_request: int | None, scope: RootScope | None = None) -> tuple[AiCallRequest, bool]:
        """(요청, 일부만 보냈는가). 팀원은 요청 한 번의 예상 크기가 한도를 넘으면 본문을 잘라 맞춘다(AI04)."""
        token = self._marker()
        full = d.markdown or ""
        text = full[:MAX_INPUT_CHARS]
        root_path = scope.path if scope is not None else None
        system = prompts.analyze_system_prompt(language, max_depth, token, root_path)
        headings = prompts.headings(d.markdown)
        offered = [c for c in categories if c.id in scope.subtree] if scope is not None else categories

        def build(body: str, cut: bool) -> AiCallRequest:
            return AiCallRequest(
                purpose=ANALYZE, system_prompt=system,
                input_text=prompts.analyze_input(d.original_name, d.kind, body, cut, headings, offered, token,
                                                 path_source=categories),
                schema=prompts.ANALYZE_SCHEMA)

        request = build(text, len(full) > len(text))
        if per_request is not None:
            fixed = len(request.system_prompt) + len(request.input_text) - len(text)
            budget = quota_rules.input_chars_budget(per_request, fixed)
            if len(text) > budget:
                text = text[:budget]
                request = build(text, True)
        return request, len(text) < len(full)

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

    def _write(self, ctx: JobContext, analysis, truncated: bool, uncategorized: int | None,
               max_depth: int = 1) -> str:
        with self._uow_factory() as uow:
            store = uow.analysis_store
            d = store.load_document(ctx.document_id, for_update=True)
            if d is None or d.deleted:
                return SKIPPED
            changes: dict[str, object] = {}
            skipped: list[str] = []
            created: list[tuple[int, str, str, int | None, int]] = []  # (번호, 이름, 설명, 부모, 깊이)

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
                    target, created = self._ensure_path(store, analysis, uncategorized, max_depth)
                    categories = {c.id: c for c in store.active_categories()}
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
            for cid, name, description, parent, depth in created:
                store.add_change_item(change_set, "category", cid, "created", None,
                                      {"name": name, "description": description, "parent_id": parent, "depth": depth})
            snapshot = {**snapshot_of({**before, "title_locked": d.title_locked, "summary_locked": d.summary_locked,
                                       "category_locked": d.category_locked}),
                        "category_reason": d.category_reason}  # 잠금까지 담아 두어야 옛 버전으로 되돌릴 때 함께 돌아온다
            store.add_version(d.id, snapshot, "ai", ctx.requested_by, change_set)
            store.write_analysis(d.id, changes, status.value, detail)

            final_category = changes.get("category_id", d.category_id) or uncategorized
            if not store.star_exists(d.id):
                info = categories.get(final_category)
                # 카테고리의 별 원 안에 들도록 자료 수·깊이로 퍼짐을 정한다(FR118)
                spread = star_spread(store.category_document_count(final_category), info.depth if info else 1)
                store.insert_star(d.id, star_position(_center(info), d.id, list(d.embedding) if d.embedding else None,
                                                      spread))

            login = store.account_login(ctx.requested_by)
            # 소유자가 팀원의 자료를 대신 정리했으면 "누구를 위해"는 올린 사람이다(AI05). 사용량은 소유자 몫이다.
            proxy_for = ctx.payload.get("on_behalf_of_account_id")
            on_behalf = (store.account_login(proxy_for) if proxy_for else None) or login
            title = changes.get("title", d.title) or d.original_name
            for cid, name, description, parent, depth in created:
                store.append_audit(AuditEntry(
                    "ai", ctx.requested_by, login, on_behalf, "category.created", "category", cid, name,
                    {"description": description, "document_id": d.id, "parent_id": parent, "depth": depth},
                    change_set))
            detail = {"changed": sorted(k for k in changes if k != "category_by"), "skipped_locked": skipped,
                      "category_id": final_category, "partial_summary": truncated, "job_id": ctx.job_id}
            if proxy_for:
                detail.update(on_behalf=True, processed_by=login, uploader=on_behalf)
            store.append_audit(AuditEntry(
                "ai", ctx.requested_by, login, on_behalf, "document.analyzed", "document", d.id, title,
                detail, change_set))
            store.increment_counter(REVIEW_COUNTER_KEY)
            uow.ai_jobs.enqueue("reindex", "ingest", {"document_id": d.id, "scope": "meta"},
                                priority=PRIORITY_REINDEX, requested_by=ctx.requested_by, document_id=d.id)
        return DONE

    def _ensure_path(self, store, analysis, uncategorized: int | None,
                     max_depth: int) -> tuple[int | None, list[tuple[int, str, str, int | None, int]]]:
        """경로를 위에서부터 따라가며 있는 노드는 다시 쓰고, 없는 노드는 만든다(`ensure_category_path`, 소유자의 분류 뿌리와 같은 코드)."""
        description = analysis.new_category[1] if analysis.new_category else ""
        return ensure_category_path(store, analysis.new_path, uncategorized, max_depth, description)
