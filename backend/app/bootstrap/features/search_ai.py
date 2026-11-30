"""검색과 AI(정리, 자동 관리, 답변) 조립 (설계 §3.2-4). 진짜 도구를 고르는 곳이다.

내놓는 이름:
  search.documents, search.request_answer, search.get_job            (api가 쓴다)
  ai.runner, ai.analyze_document, ai.review_categories, ai.answer_question,
  ai.check_category_review                                          (worker가 쓴다)
  galaxy.request_relayout(api), galaxy.relayout(worker)              다시 배치
쓰는 이름: `embedder`(다른 작업 줄이 내놓는다. 없으면 키워드 검색만). 부를 때마다 찾으므로 조립 순서와 상관없다.
설정(app_settings): ai.model(기본 sonnet), ai.output_mode(schema | text_json), ai.output_language(기본 ko).
"""
import os
from collections.abc import Callable, Mapping
from datetime import UTC, datetime

from app.adapters.outbound.claude.cli_runner import ClaudeCliRunner, ClaudeOptions
from app.adapters.outbound.system.process import SubprocessRunner
from app.application.analyze.analyze_document import AnalyzeDocument
from app.application.analyze.category_review import ReviewCategories
from app.application.analyze.scheduled import CheckCategoryReview
from app.application.documents.status import StatusQueries
from app.application.galaxy.relayout import RelayoutGalaxy, RequestRelayout
from app.application.quota.service import QuotaService
from app.application.search.answers import AnswerQuestion, GetJob, RequestAnswer
from app.application.search.search_documents import SearchDocuments

DEFAULT_MODEL = "sonnet"


def utc_now() -> datetime:
    return datetime.now(UTC)


class _QueryEmbedder:
    """다른 작업 줄의 Embedder를 검색 포트 모양으로 감싼다. 모델 이름 칸이 있으면 함께 알린다."""

    def __init__(self, embedder) -> None:
        self._embedder = embedder
        name = getattr(embedder, "model_name", None) or getattr(embedder, "model", None)
        self.model_name = name if isinstance(name, str) and name else None

    def embed_query(self, text: str):
        return self._embedder.embed_query(text)


def embedder_provider(container) -> Callable[[], _QueryEmbedder | None]:
    def provide():
        embedder = container.get_optional("embedder")
        return _QueryEmbedder(embedder) if embedder is not None else None

    return provide


def claude_options(uow_factory) -> Callable[[], ClaudeOptions]:
    def read() -> ClaudeOptions:
        with uow_factory() as uow:
            store = uow.analysis_store
            model = store.get_setting("ai.model", DEFAULT_MODEL)
            mode = store.get_setting("ai.output_mode", "schema")
        return ClaudeOptions(model=str(model or DEFAULT_MODEL), output_mode=str(mode or "schema"))

    return read


def wire(container, env: Mapping[str, str] | None = None) -> None:
    env = os.environ if env is None else env
    uow = container.uow
    container.provide("clock", utc_now)  # 한도의 "하루"를 세는 시계. 시험에서 바꿔 끼운다
    quota = QuotaService(uow, clock=container.get("clock"))
    container.provide("quota.service", quota)
    container.replace("status_queries", StatusQueries(uow, quota=quota))
    search = SearchDocuments(uow, embedder_provider(container))
    container.provide("search.documents", search)
    container.provide("search.request_answer", RequestAnswer(uow, clock=utc_now, quota=quota))
    container.provide("search.get_job", GetJob(uow))

    runner = ClaudeCliRunner(SubprocessRunner(), env, claude_options(uow), clock=utc_now)
    container.provide("ai.runner", runner)
    container.provide("ai.analyze_document", AnalyzeDocument(uow, runner, clock=utc_now, quota=quota))
    container.provide("ai.review_categories", ReviewCategories(uow, runner, clock=utc_now))
    container.provide("ai.answer_question", AnswerQuestion(uow, search, runner, clock=utc_now, quota=quota))
    container.provide("ai.check_category_review", CheckCategoryReview(uow))
    container.provide("galaxy.request_relayout", RequestRelayout(uow))
    container.provide("galaxy.relayout", RelayoutGalaxy(uow))
