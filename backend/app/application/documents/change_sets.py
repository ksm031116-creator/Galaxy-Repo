"""AI 작업 묶음 목록과 통째로 되돌리기 (FR72, 설계 §10.4)."""
from collections.abc import Callable

from app.application.audit.writer import Actor
from app.application.documents.service import decode_cursor, encode_cursor
from app.application.documents.views import iso
from app.application.errors import AppError
from app.application.ports.jobs import KIND_REINDEX
from app.domain.change_sets import plan_revert
from app.domain.versions import snapshot_of

DEFAULT_LIMIT = 50
MAX_LIMIT = 200
_META_FIELDS = {"title", "summary", "keywords"}


def _view(row: dict) -> dict:
    login = row.get("login_id")
    return {"id": row["id"], "kind": row["kind"], "at": iso(row["created_at"]),
            "actor": {"kind": row["actor_kind"], "login_id": login, "on_behalf_of": login},
            "summary": row["summary"], "item_count": row["item_count"], "reverted_at": iso(row["reverted_at"])}


class ChangeSetService:
    def __init__(self, uow_factory: Callable) -> None:
        self._uow = uow_factory

    def list(self, limit: int | None = None, cursor: str | None = None) -> dict:
        n = min(max(limit or DEFAULT_LIMIT, 1), MAX_LIMIT)
        with self._uow() as uow:
            rows = uow.change_sets.list_ai(n + 1, decode_cursor(cursor))
        page = rows[:n]
        return {"items": [_view(r) for r in page], "next_cursor": encode_cursor(page[-1]["id"]) if len(rows) > n else None}

    def revert(self, actor: Actor, set_id: int) -> None:
        with self._uow() as uow:
            cs = uow.change_sets.get(set_id, for_update=True)
            if cs is None:
                raise AppError("change_set.not_found")
            if cs["reverted_at"] is not None:
                raise AppError("change_set.already_reverted")
            items = uow.change_sets.items(set_id)
            docs = {}
            for doc_id in {i["target_id"] for i in items if i["target_type"] == "document"}:
                doc = uow.documents.get(doc_id, for_update=True)
                if doc is not None:
                    docs[doc_id] = doc
            cat_ids = [i["target_id"] for i in items if i["target_type"] == "category"]
            plan = plan_revert(items, docs, uow.change_sets.categories(cat_ids) if cat_ids else {},
                               category_exists=uow.categories_read.exists,
                               uncategorized_id=uow.versions_read.uncategorized_id())
            new_set = uow.change_sets.create_revert_set(actor.kind, actor.account_id, "change_set.reverted")
            for doc_id, fields in plan.doc_changes.items():
                doc = docs[doc_id]
                uow.document_versions.add_snapshot(doc_id, snapshot_of(doc), actor.kind, actor.account_id)
                uow.documents.update(doc_id, fields, bump_version=True)
                for name, value in fields.items():
                    uow.change_sets.add_item(new_set, "document", doc_id, name, doc.get(name), value)
                if _META_FIELDS & set(fields):
                    uow.jobs.enqueue(KIND_REINDEX, "ingest", {"document_id": doc_id, "scope": "meta"},
                                     document_id=doc_id, requested_by=actor.account_id)
            for op, cat_id, value in plan.category_ops:
                cat = uow.change_sets.categories([cat_id])[cat_id]
                if op == "rename":
                    uow.change_sets.rename_category(cat_id, value)
                    uow.change_sets.add_item(new_set, "category", cat_id, "name", cat["name"], value)
                else:
                    uow.change_sets.unmerge_category(cat_id)
                    uow.change_sets.add_item(new_set, "category", cat_id, "merged_into_id", cat["merged_into_id"], None)
            uow.change_sets.mark_reverted(set_id)
            uow.audit.append(
                actor_kind=actor.kind, actor_account_id=actor.account_id, actor_login_id=actor.login_id,
                on_behalf_of=actor.on_behalf_of, action="change_set.reverted", target_type=None, target_id=None,
                target_title=None, change_set_id=new_set,
                detail={"reverted_change_set_id": set_id, "documents": sorted(plan.doc_changes),
                        "category_ops": [[op, cid] for op, cid, _ in plan.category_ops], "skipped": plan.skipped,
                        "notes": plan.notes})
