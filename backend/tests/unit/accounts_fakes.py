"""계정·휴지통·변경 로그 읽기 테스트용 가짜들. tests/unit/fakes.py 의 Store/FakeUow 를 이어 쓴다."""
import copy
from datetime import datetime, timedelta, timezone

from tests.unit.fakes import FakeUow, Store, _Audit, _Docs

T0 = datetime(2026, 11, 30, 12, 0, 0, tzinfo=timezone.utc)


class FakeClock:
    def __init__(self, start=T0):
        self.t = start

    def now(self):
        return self.t

    def advance(self, **kw):
        self.t += timedelta(**kw)


class FakeHasher:
    def __init__(self):
        self.verify_calls = 0

    def hash(self, password):
        return "h$" + password

    def verify(self, password_hash, password):
        self.verify_calls += 1
        return password_hash == "h$" + password


class FakeTokens:
    def __init__(self):
        self.n = 0

    def new_token(self):
        self.n += 1
        return f"tok-{self.n}"

    def digest(self, token):
        return "d:" + token


class FakeCodes:
    def __init__(self, *codes):
        self.codes = list(codes) or ["ABCDEFGHJKMNPQRS"]

    def new_code(self):
        return self.codes.pop(0) if len(self.codes) > 1 else self.codes[0]


class AccStore(Store):
    def __init__(self, owner_status="setup_pending"):
        super().__init__()
        self.accounts = {1: dict(id=1, login_id="owner", role="owner", status=owner_status, password_hash=None,
                                 failed_logins=0, locked_until=None, created_at=T0)}
        self.sessions = {}
        self.setup_hash = None
        self.categories[1]["merged_into_id"] = None
        self.categories[2]["merged_into_id"] = None
        self.categories[1]["parent_id"] = None


class _Accounts:
    def __init__(self, s):
        self.s = s

    def _copy(self, r):
        return copy.deepcopy(r) if r else None

    def get(self, account_id, for_update=False):
        return self._copy(self.s.accounts.get(account_id))

    def find_by_login(self, login_id, for_update=False):
        for r in self.s.accounts.values():
            if r["login_id"].casefold() == login_id.casefold():
                return self._copy(r)
        return None

    def get_owner(self, for_update=False):
        return self._copy(next((r for r in self.s.accounts.values() if r["role"] == "owner"), None))

    def count_pending(self):
        return sum(r["status"] == "pending" for r in self.s.accounts.values())

    def create_pending(self, login_id, password_hash, now):
        if self.find_by_login(login_id):
            return None
        i = self.s.new_id()
        self.s.accounts[i] = dict(id=i, login_id=login_id, role="member", status="pending",
                                  password_hash=password_hash, failed_logins=0, locked_until=None, created_at=now)
        return i

    def reset_to_pending(self, account_id, password_hash):
        r = self.s.accounts[account_id]
        r.update(status="pending", password_hash=password_hash, failed_logins=0, locked_until=None)

    def set_status(self, account_id, status):
        self.s.accounts[account_id]["status"] = status

    def complete_owner_setup(self, account_id, password_hash):
        self.s.accounts[account_id].update(password_hash=password_hash, status="approved", failed_logins=0,
                                           locked_until=None)

    def record_failure(self, account_id, failed_logins, locked_until):
        self.s.accounts[account_id].update(failed_logins=failed_logins, locked_until=locked_until)

    def reset_failures(self, account_id):
        self.s.accounts[account_id].update(failed_logins=0, locked_until=None)

    def list_all(self):
        rows = [copy.deepcopy(r) for r in self.s.accounts.values() if r["status"] != "deleted"]
        return sorted(rows, key=lambda r: (r["status"] != "pending", r["id"]))

    def get_setup_hash(self):
        return self.s.setup_hash

    def set_setup_hash(self, h):
        self.s.setup_hash = h

    def clear_setup_hash(self):
        self.s.setup_hash = None


class _Sessions:
    def __init__(self, s):
        self.s = s

    def create(self, token_hash, account_id, now, expires_at):
        self.s.sessions[token_hash] = dict(token_hash=token_hash, account_id=account_id, last_seen_at=now,
                                           expires_at=expires_at)

    def get(self, token_hash):
        r = self.s.sessions.get(token_hash)
        if r is None:
            return None
        a = self.s.accounts[r["account_id"]]
        return {**r, "login_id": a["login_id"], "role": a["role"], "status": a["status"]}

    def touch(self, token_hash, now, expires_at):
        self.s.sessions[token_hash].update(last_seen_at=now, expires_at=expires_at)

    def delete(self, token_hash):
        self.s.sessions.pop(token_hash, None)

    def delete_for_account(self, account_id):
        for k in [k for k, v in self.s.sessions.items() if v["account_id"] == account_id]:
            del self.s.sessions[k]


class _DocsExt(_Docs):
    def _filtered(self, category_id, status, kind):
        if isinstance(category_id, (list, tuple)):
            rows = [d for d in self.s.docs.values() if not d["deleted_at"] and d["category_id"] in category_id]
            if status:
                rows = [d for d in rows if d["status"] == status]
            if kind:
                rows = [d for d in rows if d["kind"] == kind]
            return sorted(rows, key=lambda d: -d["id"])
        return super()._filtered(category_id, status, kind)


class _Trash:
    def __init__(self, s):
        self.s = s
        self._docs = _Docs(s)

    def list_trashed(self):
        rows = sorted((d for d in self.s.docs.values() if d["deleted_at"]),
                      key=lambda d: (d["deleted_at"], d["id"]), reverse=True)
        return [self._docs._view(d) for d in rows]

    def get_trashed(self, doc_id, for_update=False):
        d = self.s.docs.get(doc_id)
        return self._docs._view(d) if d and d["deleted_at"] else None

    def restore(self, doc_id, category_id):
        self.s.docs[doc_id].update(deleted_at=None, purge_after=None, category_id=category_id)

    def uncategorized_id(self):
        return 1


class _CategoryTree:
    def __init__(self, s):
        self.s = s

    def graph(self):
        return {i: {"parent_id": c.get("parent_id"), "deleted": bool(c["deleted_at"]),
                    "merged_into_id": c.get("merged_into_id")} for i, c in self.s.categories.items()}

    def descendants(self, category_id):
        out, todo = {category_id}, [category_id]
        while todo:
            cur = todo.pop()
            for i, c in self.s.categories.items():
                if c.get("parent_id") == cur and not c["deleted_at"] and i not in out:
                    out.add(i)
                    todo.append(i)
        return sorted(out)


class _AuditStamped(_Audit):
    def append(self, **kw):
        kw.setdefault("change_set_id", None)
        self.s.audit.append({"id": len(self.s.audit) + 1, "at": self.s.clock_now(), **kw})


class _AuditRead:
    def __init__(self, s):
        self.s = s

    def list(self, *, actor_kind=None, login_id=None, action=None, document_id=None, before_id=None, limit=50):
        rows = list(self.s.audit)
        if actor_kind:
            rows = [r for r in rows if r["actor_kind"] == actor_kind]
        if login_id:
            rows = [r for r in rows if login_id in (r["actor_login_id"], r["on_behalf_of"])]
        if action:
            rows = [r for r in rows if r["action"] == action]
        if document_id is not None:
            rows = [r for r in rows if r["target_type"] == "document" and r["target_id"] == document_id]
        if before_id is not None:
            rows = [r for r in rows if r["id"] < before_id]
        return [copy.deepcopy(r) for r in sorted(rows, key=lambda r: -r["id"])[:limit]]


class AccountsUow(FakeUow):
    def __init__(self, store):
        super().__init__(store)
        store.clock_now = getattr(store, "clock_now", lambda: T0)
        self.documents = _DocsExt(store)
        self.audit = _AuditStamped(store)
        self.accounts = _Accounts(store)
        self.sessions = _Sessions(store)
        self.trash = _Trash(store)
        self.category_tree = _CategoryTree(store)
        self.audit_read = _AuditRead(store)
