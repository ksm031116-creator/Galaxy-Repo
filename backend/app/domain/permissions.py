"""권한 표 하나(설계 §10.2). 소유자만 하는 일은 관리 기능, 완전 삭제, 카테고리 지우기뿐이다(FR55, FR18)."""

MEMBER_ACTIONS = frozenset({
    "documents.upload", "documents.read", "documents.edit", "documents.delete", "documents.restore",
    "search.use", "ai.answer", "galaxy.read", "audit.read", "trash.read",
})
OWNER_ONLY_ACTIONS = frozenset({"accounts.manage", "documents.purge", "settings.manage", "documents.import_history",
                              "categories.delete"})


def can(role: str | None, action: str) -> bool:
    if role == "owner":
        return action in MEMBER_ACTIONS or action in OWNER_ONLY_ACTIONS
    if role == "member":
        return action in MEMBER_ACTIONS
    return False
