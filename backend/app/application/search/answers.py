"""AI 답변 (FR22, 설계 §5.2 7~10, §6.2): 요청 받기(api), 처리(worker), 작업 보기(api).

결정 사항:
- api에는 토큰이 없다(§6.1). 그래서 worker가 1분마다 적는 `ai.token_present`(GET /api/status와 같은 값)를
  보고, true가 아니면 503 `ai.unavailable`로 답한다. 한도로 멈춘 동안에는 받아 두고 기다린다.
- 질문은 1~1000자. 답에는 메타 조각(요약)을 빼고 본문 조각 위 6개만 보낸다(원문 인용만 근거로 삼기 위해).
- 보낼 조각이 하나도 없으면 Claude를 부르지 않고 "찾지 못했다"를 저장한다.
- 답이 인용한 조각 밖의 말을 눈에 띄게 덧붙였으면(`domain.grounding`) 답을 통과한 인용 글로 줄여 저장한다(인용은 그대로).
- 인용이 하나도 통과하지 못하면 found=false, answer="", citations=[].
- 작업 보기의 error_code는 last_error 앞의 코드(`ai.timeout` 등). 코드가 없는 실패는 `job.failed`.
"""
import re
import secrets
from collections.abc import Callable, Mapping
from datetime import datetime

from app.application.analyze import prompts
from app.application.analyze.ai_lane import (
    DEFERRED,
    DONE,
    FAILED,
    LANGUAGE_KEY,
    active_pause,
    defer_for_pause,
    handle_failure,
    load_context,
    record_usage,
)
from app.application.ports.ai_jobs import PRIORITY_ANSWER
from app.application.ports.ai_runner import ANSWER, AiBadOutput, AiCallError, AiCallRequest, AiRunner
from app.application.search.search_documents import SearchDocuments
from app.domain import quota as quota_rules
from app.domain.ai_output import InvalidAiOutput, validate_answer
from app.domain.citations import Citation, filter_valid_citations
from app.domain.grounding import is_grounded

MAX_QUESTION_LEN = 1000
PASSAGE_COUNT = 6
TOKEN_PRESENT_KEY = "ai.token_present"
NOT_FOUND = {"found": False, "answer": "", "citations": []}
_CODE = re.compile(r"^([a-z_]+\.[a-z_]+)")


class AiUnavailable(Exception):
    code = "ai.unavailable"


class InvalidQuestion(ValueError):
    code = "question.invalid"


class MemberQuotaExceeded(Exception):
    code = "ai.quota_exceeded"  # 429


class MemberAiDisabled(Exception):
    code = "ai.member_disabled"  # 403


def error_code_of(last_error: str | None) -> str:
    m = _CODE.match(last_error or "")
    return m.group(1) if m else "job.failed"


class RequestAnswer:
    def __init__(self, uow_factory: Callable[[], object], clock: Callable[[], datetime], quota=None) -> None:
        self._uow_factory = uow_factory
        self._clock = clock
        self._quota = quota  # QuotaService. 없으면 한도를 보지 않는다

    def run(self, question: object, actor=None) -> int:
        """actor: 묻는 사람. 사용량과 한도는 이 사람 몫이다. 없으면 소유자로 본다(옛 호출)."""
        if not isinstance(question, str) or not question.strip() or len(question.strip()) > MAX_QUESTION_LEN:
            raise InvalidQuestion()
        question = question.strip()
        with self._uow_factory() as uow:
            if uow.analysis_store.get_setting(TOKEN_PRESENT_KEY) is not True:
                raise AiUnavailable()
            jobs = uow.ai_jobs
            asker = actor.account_id if actor is not None and actor.account_id is not None else None
            if actor is not None and actor.role == "member" and self._quota is not None:
                decision = self._quota.check(uow, asker)  # 팀원은 바로 거절한다(AI05, AI07)
                if not decision.allowed:
                    raise MemberAiDisabled() if decision.reason == "ai.member_disabled" else MemberQuotaExceeded()
            return jobs.enqueue("answer", "ai", {"question": question}, priority=PRIORITY_ANSWER,
                                requested_by=asker if asker is not None else jobs.owner_account_id())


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
        quota=None,
    ) -> None:
        self._uow_factory = uow_factory
        self._search = search
        self._ai = ai
        self._clock = clock
        self._marker = marker_factory
        self._quota = quota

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
            per_request = None
            if self._quota is not None:
                decision = self._quota.check(uow, ctx.requested_by)
                if not decision.allowed:  # 요청한 뒤에 한도가 찼거나 꺼졌다. 답변은 기다리지 않고 코드로 실패한다
                    code = "ai.member_disabled" if decision.reason == "ai.member_disabled" else "ai.quota_exceeded"
                    uow.ai_jobs.fail(ctx.job_id, f"{code}: member allowance")
                    return FAILED
                per_request = self._quota.per_request_limit(uow, ctx.requested_by)
            language = prompts.language_name(store.get_setting(LANGUAGE_KEY, "ko"))
        question = str(ctx.payload.get("question") or "").strip()
        passages, _ = self._search.passages(question, count=PASSAGE_COUNT)
        if not passages:
            return self._store_result(job_id, NOT_FOUND)
        with self._uow_factory() as uow:
            rows = uow.search_index.document_rows(sorted({p.document_id for p in passages}))
        titles = {i: (r.get("title") or r.get("original_name") or "") for i, r in rows.items()}

        token = self._marker()
        system = prompts.answer_system_prompt(language, token)
        sent = list(passages)

        def build() -> AiCallRequest:
            return AiCallRequest(
                ANSWER, system,
                prompts.answer_input(question, [(p.chunk_id, titles.get(p.document_id), p.heading_path, p.text)
                                                for p in sent], token),
                prompts.ANSWER_SCHEMA)

        request = build()
        if per_request is not None:  # 요청 한 번의 크기 한도: 뒤쪽 조각부터 덜어 내 맞춘다(하나는 남긴다)
            while len(sent) > 1 and quota_rules.estimate_tokens(
                    len(request.system_prompt) + len(request.input_text)) > per_request:
                sent.pop()
                request = build()
        try:
            result = self._ai.run(request)
        except AiCallError as err:
            record_usage(self._uow_factory, ctx, ANSWER, err.usage, err.model, at=self._clock())
            return handle_failure(self._uow_factory, self._clock, ctx, err)
        record_usage(self._uow_factory, ctx, ANSWER, result.usage, result.model, result.duration_ms,
                     at=self._clock())
        try:
            answer = validate_answer(result.data)
        except InvalidAiOutput as exc:
            return handle_failure(self._uow_factory, self._clock, ctx, AiBadOutput(str(exc)))

        by_id = {p.chunk_id: p for p in sent}
        valid = filter_valid_citations([Citation(c.chunk_id, c.quote) for c in answer.citations],
                                       {cid: p.text for cid, p in by_id.items()})
        if not answer.found or not valid:
            return self._store_result(job_id, NOT_FOUND)
        citations = [
            {"document_id": by_id[c.chunk_id].document_id, "title": titles.get(by_id[c.chunk_id].document_id, ""),
             "quote": c.quote.strip(), "heading_path": by_id[c.chunk_id].heading_path}
            for c in valid
        ]
        text = answer.answer
        sources = [by_id[c.chunk_id].text for c in valid] + [question]
        if not is_grounded(text, sources):  # 문서에 없는 설명이 섞였다: 문서가 말한 것(인용 글)만 남긴다
            text = " ".join(c["quote"] for c in citations)[: prompts.MAX_ANSWER_LEN]
        return self._store_result(job_id, {"found": True, "answer": text, "citations": citations})
