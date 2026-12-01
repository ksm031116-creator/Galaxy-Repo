"""자료들의 변경 목록을 본문 없이 만든다 (Yggdrasil 규모). 목록·나무·차이·원본 내려받기·줄 수 채우기가 함께 쓴다."""
from app.application.errors import AppError
from app.domain.commits import plan_commits


def _audit_by_document(audit: list[dict], ids: list[int]) -> dict[int, list[dict]]:
    """변경 로그를 자료별로 나눈다(순서 유지). 자료마다 전체 로그를 훑지 않게 해서 자료 수에 비례하게 한다.

    자료에 닿는 줄: 그 자료가 대상(`target_id`)인 줄, 그 자료를 되돌린 변경 묶음 줄. `plan_commits` 가 같은 규칙으로
    다시 거르므로 결과는 전체 로그를 넘긴 것과 같다.
    """
    wanted = set(ids)
    out: dict[int, list[dict]] = {i: [] for i in ids}
    for e in audit:
        targets = {e.get("target_id")}
        if e["action"] == "change_set.reverted":
            targets |= set((e.get("detail") or {}).get("documents") or [])
        for doc_id in targets & wanted:
            out[doc_id].append(e)
    return out


def commits_of(uow, docs: list[dict]) -> dict[int, list[dict]]:
    """자료 번호 -> 오래된 것부터의 커밋들(`state` 에는 본문 지문). 줄 수는 `line_stats.ensure_line_counts` 로 채운다."""
    if not docs:
        return {}
    ids = [d["id"] for d in docs]
    versions = uow.yggdrasil.versions_for(ids)
    audit = _audit_by_document(uow.yggdrasil.audit_for(ids), ids)
    marks = uow.change_marks.for_documents(ids)  # 가져온 이력(FR114)의 원래 시각과 메모
    return {d["id"]: plan_commits(d, versions[d["id"]], audit[d["id"]], marks.get(d["id"])) for d in docs}


def public(commit: dict) -> dict:
    return {k: v for k, v in commit.items() if k not in ("state", "line_key")}


def find_commit(commits: list[dict], commit_id: str) -> dict:
    for c in commits:
        if c["id"] == commit_id:
            return c
    raise AppError("commit.not_found")
