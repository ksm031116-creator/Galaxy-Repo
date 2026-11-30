"""검색·AI 조립: 내놓는 이름, 진짜 Claude 어댑터, Embedder 감싸기, 토큰 유무."""
from app.adapters.outbound.claude.cli_runner import ClaudeCliRunner
from app.bootstrap.container import Container, build_container
from app.bootstrap.features import search_ai
from app.bootstrap.settings import load_settings

NAMES = (
    "search.documents", "search.request_answer", "search.get_job", "ai.runner", "ai.analyze_document",
    "ai.review_categories", "ai.answer_question", "ai.check_category_review", "ai.release_waits", "ai.report_state",
)


def test_build_container_provides_every_search_and_ai_service():
    c = build_container(load_settings({}), connect=lambda: None)
    for name in NAMES:
        assert c.get(name) is not None, name
    assert isinstance(c.get("ai.runner"), ClaudeCliRunner)


def test_embedder_is_looked_up_lazily_and_wrapped_with_its_model_name():
    c = Container(load_settings({}), connect=lambda: None)
    provide = search_ai.embedder_provider(c)
    assert provide() is None

    class Emb:
        model = "paraphrase-multilingual-MiniLM-L12-v2"

        def embed_query(self, text):
            return [1.0, 2.0]

    c.provide("embedder", Emb())
    wrapped = provide()
    assert wrapped.model_name == "paraphrase-multilingual-MiniLM-L12-v2"
    assert wrapped.embed_query("x") == [1.0, 2.0]


def test_report_state_reads_the_token_from_the_environment_each_time():
    env = {}
    c = Container(load_settings({}), connect=lambda: None)
    search_ai.wire(c, env=env)
    report = c.get("ai.report_state")
    assert report._token_present() is False
    env["CLAUDE_CODE_OAUTH_TOKEN"] = "tok"
    assert report._token_present() is True
