"""변환 줄 처리기 등록과 예약 일, 켜질 때 되살리기 호출."""
from types import SimpleNamespace

from app.adapters.inbound.http.documents import content_disposition
from app.adapters.inbound.worker import ingest_jobs
from app.adapters.inbound.worker.main import recover_running_jobs
from app.adapters.inbound.worker.registry_core import JobHandlerRegistry
from tests.unit.fakes import FakeUow, Store


class Queue:
    def __init__(self):
        self.calls = []

    def release_due_waiting(self):
        self.calls.append("release")
        return 0

    def enqueue_daily(self, kind, lane):
        self.calls.append(("daily", kind, lane))
        return True

    def requeue_running(self):
        self.calls.append("requeue")
        return 2


def make_container(store, token=False):
    q = Queue()
    pipe = SimpleNamespace(handle_convert=lambda j: None, handle_fetch=lambda j: None, handle_reindex=lambda j: None)
    purged = []
    parts = {"ingest_pipeline": pipe, "purge_service": SimpleNamespace(purge_due=lambda: purged.append(1)), "job_queue": q}
    c = SimpleNamespace(settings=SimpleNamespace(claude_token_present=token), uow=lambda: FakeUow(store),
                        get=parts.__getitem__, get_optional=parts.get)
    return c, q, purged


def test_registers_four_ingest_handlers_and_three_schedules():
    c, _, purged = make_container(Store())
    r = JobHandlerRegistry()
    ingest_jobs.register(r, c)
    for kind in ("convert", "fetch", "reindex", "purge"):
        assert r.handler_for("ingest", kind) is not None
    assert r.handler_for("ai", "analyze") is None  # AI 줄 처리기는 다른 담당
    r.handler_for("ingest", "purge")(None)
    assert purged == [1]
    assert [n for n, _ in r.scheduled] == ["release_waiting_jobs", "daily_purge", "publish_ai_state"]


def test_scheduled_tasks_do_their_work():
    store = Store()
    store.settings["ai_paused_until"] = "2000-01-01T00:00:00Z"

    class Settings:
        def __init__(self, s):
            self.s = s

        def set(self, k, v):
            self.s.settings[k] = v

        def clear_if_past(self, k):
            self.s.settings.pop(k, None)

    c, q, _ = make_container(store, token=True)
    uow_factory = c.uow

    def patched():
        u = uow_factory()
        u.settings_read = Settings(store)
        return u

    c.uow = patched
    r = JobHandlerRegistry()
    ingest_jobs.register(r, c)
    for _, fn in r.scheduled:
        fn()
    assert q.calls == ["release", ("daily", "purge", "ingest")]
    assert store.settings == {"ai.token_present": True}


def test_worker_start_requeues_its_running_jobs():
    c, q, _ = make_container(Store())
    recover_running_jobs(c)
    assert q.calls == ["requeue"]
    recover_running_jobs(SimpleNamespace(get_optional=lambda name: None))  # 줄이 없으면 아무 일도 없다


def test_content_disposition_is_attachment_with_encoded_name():
    cd = content_disposition('한글 "파일"\r\n.html')
    assert cd.startswith("attachment;") and "\r" not in cd and "\n" not in cd
    assert "filename*=UTF-8''" in cd and "%ED%95%9C" in cd
    assert content_disposition("a.pdf").startswith('attachment; filename="a.pdf"')
