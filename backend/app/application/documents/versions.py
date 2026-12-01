"""버전 목록·보기·되돌리기 (FR71, 설계 §10.4). 되돌리기는 편집과 같은 길로 새 버전을 만든다."""
from collections.abc import Callable

from app.application.audit.writer import Actor, record
from app.application.documents.views import detail_view, iso
from app.application.errors import AppError
from app.application.ports.jobs import KIND_REINDEX
from app.domain.versions import changed_fields, original_of, plan_restore, snapshot_at, snapshot_of


def _version_view(row: dict, fields: list[str]) -> dict:
    return {
        "version_no": row["version_no"], "at": iso(row["created_at"]),
        "changed_by": {"kind": row["changed_by_kind"], "login_id": row.get("changed_by_login")},
        "fields": fields, "change_set_id": row.get("change_set_id"),
    }


class VersionService:
    def __init__(self, uow_factory: Callable) -> None:
        self._uow = uow_factory

    def list(self, doc_id: int) -> dict:
        with self._uow() as uow:
            doc = self._require(uow, doc_id)
            rows = uow.versions_read.list(doc_id)  # 최근 것부터
        newer, items = snapshot_of(doc), []
        for row in rows:
            items.append(_version_view(row, changed_fields(row["snapshot"], newer)))
            newer = row["snapshot"]
        return {"items": items}

    def get(self, doc_id: int, version_no: int) -> dict:
        with self._uow() as uow:
            doc = self._require(uow, doc_id)
            row = self._version(uow, doc_id, version_no)
            newer = snapshot_of(doc)
            for later in reversed([r for r in uow.versions_read.list(doc_id) if r["version_no"] > version_no]):
                newer = later["snapshot"]
                break
            snap = dict(row["snapshot"])
            cat_id = snap.get("category_id")
            snap["category"] = uow.versions_read.category_info(cat_id) if cat_id is not None else None
        return {"version": _version_view(row, changed_fields(row["snapshot"], newer)), "snapshot": snap}

    def restore(self, actor: Actor, doc_id: int, version_no: int) -> dict:
        with self._uow() as uow:
            doc = self._require(uow, doc_id, for_update=True)
            self._version(uow, doc_id, version_no)
            snapshot = snapshot_at(uow.versions_read.list(doc_id), version_no)  # 본문·원본이 채워진 그 시점의 모습
            cat = snapshot.get("category_id")
            plan = plan_restore(
                snapshot, doc, category_exists=cat is not None and uow.categories_read.exists(cat),
                uncategorized_id=uow.versions_read.uncategorized_id())
            if not plan.changed:
                return {**detail_view(doc), "restore_notes": []}
            # 원본까지 담아 두어야 이력에서 이 변경 직전의 모습을 다시 계산할 수 있다(새 버전 올리기와 같다)
            uow.document_versions.add_snapshot(doc_id, {**snapshot_of(doc), "original": original_of(doc)},
                                               actor.kind, actor.account_id)
            if plan.body is not None:
                uow.document_texts.upsert(doc_id, plan.body, doc.get("converter"), doc.get("quality_note"))
            if plan.original is not None:  # 글은 스냅샷의 것을 그대로 쓰므로 다시 변환하지 않는다
                o = plan.original
                uow.revisions.set_original(doc_id, o["content_hash"], o.get("original_name"), o.get("mime"),
                                           o.get("size_bytes"), reconvert=False)
            fields = dict(plan.fields)
            if "category" in plan.changed:
                fields["category_by"] = "user"
            uow.documents.update(doc_id, fields, bump_version=True)
            after = self._require(uow, doc_id)
            record(uow, actor, "document.version_restored", after,
                   {"version_no": version_no, "fields": plan.changed, "notes": plan.notes})
            if plan.reindex_scope:
                uow.jobs.enqueue(KIND_REINDEX, "ingest", {"document_id": doc_id, "scope": plan.reindex_scope},
                                 document_id=doc_id, requested_by=actor.account_id)
            return {**detail_view(after), "restore_notes": plan.notes}

    @staticmethod
    def _require(uow, doc_id: int, for_update: bool = False) -> dict:
        doc = uow.documents.get(doc_id, for_update=for_update)
        if doc is None:
            raise AppError("document.not_found")
        return doc

    @staticmethod
    def _version(uow, doc_id: int, version_no: int) -> dict:
        row = uow.versions_read.get(doc_id, version_no)
        if row is None:
            raise AppError("version.not_found")
        return row
