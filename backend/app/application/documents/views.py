"""저장소가 돌려준 자료 줄(dict)을 API_CONTRACT 의 DocumentSummary / DocumentDetail 모양으로 바꾼다."""
from datetime import datetime, timezone


def iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def summary_view(row: dict) -> dict:
    cat = row.get("category")
    up = row.get("uploader")
    return {
        "id": row["id"],
        "kind": row["kind"],
        "title": row["title"],
        "original_name": row["original_name"],
        "mime": row["mime"],
        "size_bytes": row["size_bytes"],
        "status": row["status"],
        "status_detail": row["status_detail"],
        "summary": row["summary"],
        "keywords": list(row["keywords"] or []),
        "partial_summary": row["partial_summary"],
        "category": cat,
        "uploaded_by": up,
        "created_at": iso(row["created_at"]),
        "updated_at": iso(row["updated_at"]),
        "deleted_at": iso(row["deleted_at"]),
    }


def detail_view(row: dict) -> dict:
    out = summary_view(row)
    out.update(
        body_markdown=row.get("markdown") or "",
        source_url=row["source_url"],
        category_reason=row["category_reason"],
        category_by=row["category_by"],
        locks={"title": row["title_locked"], "summary": row["summary_locked"], "category": row["category_locked"]},
        row_version=row["row_version"],
        has_original=row["kind"] in ("file", "paper") and bool(row["content_hash"]),
        paper=row.get("paper"),
        converter=row.get("converter"),
        quality_note=row.get("quality_note"),
        category_root=row.get("category_root"),
    )
    return out
