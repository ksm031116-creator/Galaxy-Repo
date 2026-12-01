"""카테고리 지우기 판단(FR18). 지워도 되는가만 가른다. 어디서 읽고 어떻게 지우는지는 모른다."""


def category_delete_error(*, is_uncategorized: bool, live_document_count: int) -> str | None:
    """지우면 안 되는 이유의 오류 코드. 지워도 되면 None.

    live_document_count 는 그 카테고리와 아래 카테고리에 든, 휴지통에 없는 자료 수다.
    """
    if is_uncategorized:
        return "category.protected"
    if live_document_count > 0:
        return "category.not_empty"
    return None
