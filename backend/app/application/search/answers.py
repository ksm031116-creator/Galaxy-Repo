"""AI 답변 (FR22, 설계 §5.2 7~10, §6.2): 요청 받기(api), 처리(worker), 작업 보기(api).

결정 사항:
- api에는 토큰이 없다(§6.1). 그래서 worker가 1분마다 적는 `ai.worker_state`를 보고, 토큰이 없거나
  5분 넘게 소식이 없으면 503 `ai.unavailable`로 답한다.
- 질문은 1~1000자. 답에는 메타 조각(요약)을 빼고 본문 조각 위 6개만 보낸다(원문 인용만 근거로 삼기 위해).
- 보낼 조각이 하나도 없으면 Claude를 부르지 않고 "찾지 못했다"를 저장한다.
- 인용이 하나도 통과하지 못하면 found=false, answer="", citations=[].
- 작업 보기의 error_code는 last_error 앞의 코드(`ai.timeout` 등). 코드가 없는 실패는 `job.failed`.
"""
import re
import secrets
from collections.abc import Callable, Mapping
from datetime import datetime, timedelta

from app.application.analyze import prompts
from app.application.analyze.ai_lane import (
    DEFERRED,
    DONE,
    LANGUAGE_KEY,
    active_pause,
    defer_for_pause,
    handle_failure,
    load_context,
    parse_time,
    record_usage,
)
from app.application.analyze.scheduled import WORKER_STATE_KEY
from app.application.ports.ai_jobs import PRIORITY_ANSWER
from app.application.ports.ai_runner import ANSWER, AiBadOutput, AiCallError, AiCallRequest, AiRunner
from app.application.search.search_documents import SearchDocuments
from app.domain.ai_output import InvalidAiOutput, validate_answer
from app.domain.citations import Citation, filter_valid_citations

MAX_QUESTION_LEN = 1000
PASSAGE_COUNT = 6
WORKER_STATE_STALE = timedelta(minutes=5)
NOT_FOUND = {"found": False, "answer": "", "citations": []}
_CODE = re.compile(r"^([a-z_]+\.[a-z_]+)")


class AiUnavailable(Exception):
    code = "ai.unavailable"


class InvalidQuestion(ValueError):
    code = "question.invalid"


def error_code_of(last_error: str | None) -> str:
    m = _CODE.match(last_error or "")
    return m.group(1) if m else "job.failed"


class RequestAnswer:
    def __init__(self, uow_factory: Callable[[], object], clock: Callable[[], datetime]) -> None:
        self._uow_factory = uow_factory
        self._clock = clock

    def run(self, question: object) -> int:
        if not isinstance(question, str) or not question.strip() or len(question.strip()) > MAX_QUESTION_LEN:
            raise InvalidQuestion()
        question = question.strip()
        with self._uow_factory() as uow:
            state = uow.analysis_store.get_setting(WORKER_STATE_KEY)
            at = parse_time(state.get("at")) if isinstance(state, Mapping) else None
            fresh = at is not None and self._clock() - at <= WORKER_STATE_STALE
            if not (isinstance(state, Mapping) and state.get("token_present") is True and fresh):
                raise AiUnavailable()
            jobs = uow.ai_jobs
            return jobs.enqueue("answer", "ai", {"question": question}, priority=PRIORITY_ANSWER,
                                requested_by=jobs.owner_account_id())


class GetJob:
    def __init__(self, uow_factory: Callable[[], object]) -> None:
        self._uow_factory = uow_factory

    def run(self, job_id: int) -> dict | None:
        with self._uow_factory() as uow:
            view = uow.ai_jobs.get(job_id)
        if view is None:
            return None
        if view.status == "failed":
            code = error_code_of(view.last_error)
        elif view.status == "waiting_quota":
            m = _CODE.match(view.last_error or "")
            code = m.group(1) if m else None
        else:
            code = None
        result = view.result if view.status == "done" and view.kind == "answer" else None
        return {"id": view.id, "kind": view.kind, "status": view.status, "error_code": code, "result": result}


class AnswerQuestion:
    def __init__(
        self,
        uow_factory: Callable[[], object],
        search: SearchDocuments,
        ai: AiRunner,
        clock: Callable[[], datetime],
        marker_factory: Callable[[], str] = lambda: secrets.token_hex(8),
    ) -> None:
        self._uow_factory = uow_factory
        self._search = search
        self._ai = ai
        self._clock = clock
        self._marker = marker_factory

    def _store_result(self, job_id: int, result: Mapping) -> str:
        with self._uow_factory() as uow:
            uow.ai_jobs.set_result(job_id, dict(result))
        return DONE

    def run(self, job_id: int, payload: Mapping) -> str:
        now = self._clock()
        with self._uow_factory() as uow:
            ctx = load_context(uow, job_id, payload)
            store = uow.analysis_store
            pause = active_pause(store, now)
            if pause:
                defer_for_pause(uow, ctx, pause[0], pause[1], f"{pause[1]}: AI lane paused")
                return DEFERRED
            language = prompts.language_name(store.get_setting(LANGUAGE_KEY, "ko"))
        question = str(ctx.payload.get("question") or "").strip()
        passages, _ = self._search.passages(question, count=PASSAGE_COUNT)
        if not passages:
            return self._store_result(job_id, NOT_FOUND)
        with self._uow_factory() as uow:
            cards = uow.search_index.document_cards(sorted({p.document_id for p in passages}))
        titles = {i: (c.title or c.original_name or "") for i, c in cards.items()}

        token = self._marker()
        request = AiCallRequest(
            ANSWER,
            prompts.answer_system_prompt(language, token),
            prompts.answer_input(question, [(p.chunk_id, titles.get(p.document_id), p.heading_path, p.text)
                                            for p in passages], token),
            prompts.ANSWER_SCHEMA,
        )
        try:
            result = self._ai.run(request)
        except AiCallError as err:
            record_usage(self._uow_factory, ctx, ANSWER, err.usage, err.model)
            return handle_failure(self._uow_factory, self._clock, ctx, err)
        record_usage(self._uow_factory, ctx, ANSWER, result.usage, result.model, result.duration_ms)
        try:
            answer = validate_answer(result.data)
        except InvalidAiOutput as exc:
            return handle_failure(self._uow_factory, self._clock, ctx, AiBadOutput(str(exc)))

        by_id = {p.chunk_id: p for p in passages}
        valid = filter_valid_citations([Citation(c.chunk_id, c.quote) for c in answer.citations],
                                       {cid: p.text for cid, p in by_id.items()})
        if not answer.found or not valid:
            return self._store_result(job_id, NOT_FOUND)
        citations = [
            {"document_id": by_id[c.chunk_id].document_id, "title": titles.get(by_id[c.chunk_id].document_id, ""),
             "quote": c.quote.strip(), "heading_path": by_id[c.chunk_id].heading_path}
            for c in valid
        ]
        return self._store_result(job_id, {"found": True, "answer": answer.answer, "citations": citations})
