"""AI 일의 순서를 위한 메모리 가짜: 저장소, 작업 표, Claude 실행기, 시계."""
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime

from app.application.ports.ai_jobs import JobView
from app.application.ports.ai_runner import AiCallResult, AiUsage
from app.application.ports.analysis_store import AnalysisDocument, CategoryInfo

NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)
UNCAT = 1


def doc(id=10, **over) -> AnalysisDocument:
    base = dict(
        id=id, kind="file", original_name="brand_cases.pdf", title=None, summary=None, keywords=(),
        category_id=None, category_reason=None, title_locked=False, summary_locked=False, category_locked=False,
        status="analyzing", status_detail=None, partial_summary=False, row_version=3, deleted=False,
        markdown="# 사례\n\n커피 회사가 브랜드를 바꾼 이야기", embedding=(0.1, 0.2, 0.3), uploaded_by=7,
        category_root_id=None,
    )
    base.update(over)
    return AnalysisDocument(**base)


def cat(id, name, slot=None, **over) -> CategoryInfo:
    base = dict(id=id, name=name, description=f"{name} 설명", slot_index=slot,
                center=(float(slot or 0), 0.0, 0.0) if slot is not None else None,
                color_index=slot, is_uncategorized=id == UNCAT)
    base.update(over)
    return CategoryInfo(**base)


@dataclass
class MemoryAnalysisStore:
    docs: dict = field(default_factory=dict)
    categories: dict = field(default_factory=dict)
    settings: dict = field(default_factory=dict)
    stars: dict = field(default_factory=dict)
    versions: list = field(default_factory=list)
    change_sets: list = field(default_factory=list)
    change_items: list = field(default_factory=list)
    usage: list = field(default_factory=list)
    audit: list = field(default_factory=list)
    merged: dict = field(default_factory=dict)
    logins: dict = field(default_factory=lambda: {7: "owner"})
    locked_docs: dict = field(default_factory=dict)  # category_id -> [(id, title)] 잠긴 자료
    members: dict = field(default_factory=dict)  # category_id -> [(id, title)] 잠기지 않은 자료
    on_lock: object = None  # load_document(for_update=True) 직전에 부르는 갈고리(동시 편집 흉내)
    status_calls: list = field(default_factory=list)
    listed: dict = field(default_factory=dict)  # category_id -> [(id, title)] 나누기 제안에 보여 줄 잠기지 않은 자료
    moved: list = field(default_factory=list)  # (from, to, [ids]) 나누기로 옮긴 기록
    doc_roots: dict = field(default_factory=dict)  # category_id -> {자료 번호: 뿌리 번호} 잠기지 않은 자료
    roots_used: set = field(default_factory=set)  # 어떤 자료의 뿌리인 카테고리 번호

    def load_document(self, document_id, for_update=False):
        if for_update and self.on_lock:
            hook, self.on_lock = self.on_lock, None
            hook(self)
        return self.docs.get(document_id)

    def write_analysis(self, document_id, changes, status, status_detail):
        d = self.docs[document_id]
        self.extra_writes = {k: v for k, v in changes.items() if k not in AnalysisDocument.__dataclass_fields__}
        fields = {k: (tuple(v) if k == "keywords" else v) for k, v in changes.items()
                  if k in AnalysisDocument.__dataclass_fields__}
        self.docs[document_id] = replace(d, **fields, status=status, status_detail=status_detail,
                                         row_version=d.row_version + 1)
        return d.row_version + 1

    def set_status(self, document_id, status, status_detail):
        self.status_calls.append((document_id, status, status_detail))
        if document_id in self.docs:
            self.docs[document_id] = replace(self.docs[document_id], status=status, status_detail=status_detail)

    def add_version(self, document_id, snapshot, changed_by_kind, changed_by, change_set_id):
        self.versions.append((document_id, dict(snapshot), changed_by_kind, changed_by, change_set_id))

    def active_categories(self, with_stats=False):
        return [c for c in self.categories.values() if c.id not in self.merged]

    def lock_categories(self):
        pass

    def next_slot_index(self):
        return max([c.slot_index or 0 for c in self.categories.values()] + [0]) + 1

    def create_category(self, name, description, slot_index, center, color_index, parent_id=None, depth=1):
        new_id = max(self.categories) + 1
        self.categories[new_id] = CategoryInfo(new_id, name, description, slot_index, center, color_index, False,
                                               parent_id=parent_id, depth=depth)
        return new_id

    def list_category_documents(self, category_id, limit):
        return list(self.listed.get(category_id, []))[:limit]

    def move_documents(self, document_ids, from_id, to_id):
        pool = {i: t for i, t in self.listed.get(from_id, [])}
        moved = [(i, pool[i]) for i in document_ids if i in pool]
        self.moved.append((from_id, to_id, [m[0] for m in moved]))
        return moved

    def rename_category(self, category_id, name):
        self.categories[category_id] = replace(self.categories[category_id], name=name)

    def mark_merged(self, category_id, into_id):
        self.merged[category_id] = into_id

    def move_category_documents(self, from_id, to_id):
        moved = self.members.pop(from_id, [])
        self.members.setdefault(to_id, []).extend(moved)
        return moved

    def document_roots_in(self, category_id):
        return dict(self.doc_roots.get(category_id, {}))

    def category_roots_in_use(self):
        return set(self.roots_used)

    def count_locked_documents(self, category_id):
        return len(self.locked_docs.get(category_id, []))

    def star_exists(self, document_id):
        return document_id in self.stars

    def category_document_count(self, category_id):
        return sum(1 for d in self.docs.values() if d.category_id == category_id)

    def insert_star(self, document_id, position):
        if document_id in self.stars:
            return False
        self.stars[document_id] = position
        return True

    def create_change_set(self, kind, actor_kind, requested_by, job_id, summary):
        self.change_sets.append((kind, actor_kind, requested_by, job_id, summary))
        return len(self.change_sets)

    def add_change_item(self, change_set_id, target_type, target_id, field, before, after):
        self.change_items.append((change_set_id, target_type, target_id, field, before, after))

    def record_usage(self, job_id, account_id, purpose, model, input_tokens, output_tokens, duration_ms, estimated,
                     at=None):
        self.usage.append(dict(job_id=job_id, account_id=account_id, purpose=purpose, model=model,
                               input_tokens=input_tokens, output_tokens=output_tokens, estimated=estimated, at=at))

    def append_audit(self, entry):
        self.audit.append(entry)

    def account_login(self, account_id):
        return self.logins.get(account_id)

    def get_setting(self, key, default=None):
        return self.settings.get(key, default)

    def set_setting(self, key, value):
        self.settings[key] = value

    def delete_setting(self, key):
        self.settings.pop(key, None)

    def increment_counter(self, key):
        self.settings[key] = int(self.settings.get(key, 0)) + 1
        return self.settings[key]


@dataclass
class MemoryAiJobs:
    jobs: dict = field(default_factory=dict)
    enqueued: list = field(default_factory=list)
    deferred: list = field(default_factory=list)
    failed: list = field(default_factory=list)
    results: dict = field(default_factory=dict)
    owner: int | None = 7
    run_after: dict = field(default_factory=dict)  # job_id -> 다시 볼 시각

    def add(self, id, kind, attempts=1, payload=None, requested_by=7, document_id=None, status="running"):
        self.jobs[id] = JobView(id, kind, "ai", status, attempts, payload or {}, None, None, requested_by, document_id)

    def enqueue(self, kind, lane, payload, *, priority=0, requested_by=None, document_id=None):
        new_id = 1000 + len(self.enqueued)
        self.enqueued.append(dict(id=new_id, kind=kind, lane=lane, payload=dict(payload), priority=priority,
                                  requested_by=requested_by, document_id=document_id))
        self.jobs[new_id] = JobView(new_id, kind, lane, "queued", 0, dict(payload), None, None, requested_by,
                                    document_id)
        return new_id

    def get(self, job_id):
        return self.jobs.get(job_id)

    def has_pending(self, kind):
        return any(j.kind == kind and j.status in ("queued", "running", "waiting_quota") for j in self.jobs.values())

    def set_result(self, job_id, result):
        self.results[job_id] = result

    def defer(self, job_id, run_after, *, waiting_quota, uncount_attempt, last_error, payload_patch=None):
        self.deferred.append(dict(job_id=job_id, run_after=run_after, waiting_quota=waiting_quota,
                                  uncount=uncount_attempt, last_error=last_error, patch=dict(payload_patch or {})))
        self.run_after[job_id] = run_after
        if job_id in self.jobs:
            j = self.jobs[job_id]
            self.jobs[job_id] = replace(j, status="waiting_quota" if waiting_quota else "queued",
                                        payload={**j.payload, **(payload_patch or {})}, last_error=last_error)

    def fail(self, job_id, last_error):
        self.failed.append((job_id, last_error))
        if job_id in self.jobs:
            self.jobs[job_id] = replace(self.jobs[job_id], status="failed", last_error=last_error)

    def owner_account_id(self):
        return self.owner

    def release_waiting_due(self, now):
        n = 0
        for jid, j in list(self.jobs.items()):
            due = self.run_after.get(jid)
            if j.status == "waiting_quota" and due is not None and due <= now:
                self.jobs[jid] = replace(j, status="queued")
                n += 1
        return n

    def release_waiting_for(self, reasons):
        n = 0
        for jid, j in list(self.jobs.items()):
            if j.status == "waiting_quota" and (j.last_error or "").startswith(tuple(reasons)):
                self.jobs[jid] = replace(j, status="queued")
                n += 1
        return n


class FakeAi:
    """정해 둔 답(또는 예외)을 차례로 돌려주고 받은 요청을 기록한다."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.requests = []

    def run(self, request):
        self.requests.append(request)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return AiCallResult(data=answer, usage=AiUsage(100, 20, False), model="fake-model", duration_ms=5)


class MutableClock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


class FakeAudit:
    def __init__(self):
        self.rows = []

    def append(self, **kw):
        self.rows.append(kw)


class MemoryUsageStore:
    """MemoryAnalysisStore.usage(기록된 사용량)를 읽어 더한다. roles/logins: 계정 번호 -> 역할/ID."""

    def __init__(self, store, roles, logins):
        self.store, self.roles, self.logins = store, roles, logins

    def account_role(self, account_id):
        return self.roles.get(account_id)

    def _rows(self, start, end):
        return [r for r in self.store.usage if r.get("at") is not None and start <= r["at"] < end]

    @staticmethod
    def _n(r):
        return r["input_tokens"] + r["output_tokens"]

    def used_by_account(self, account_id, start, end):
        return sum(self._n(r) for r in self._rows(start, end) if r["account_id"] == account_id)

    def used_by_members(self, start, end):
        return sum(self._n(r) for r in self._rows(start, end) if self.roles.get(r["account_id"]) == "member")

    def by_account(self, day_start, week_start, end):
        from app.application.ports.usage import AccountUsage
        return [AccountUsage(a, self.logins[a], self.roles[a], self.used_by_account(a, day_start, end),
                             self.used_by_account(a, week_start, end)) for a in sorted(self.roles)]
