"""카테고리 지우기 판단(FR18): 미분류는 지킨다, 살아 있는 자료가 있으면 지우지 않는다. 소유자만 한다."""
import pytest

from app.domain import permissions as p
from app.domain.category_delete import category_delete_error


def test_an_empty_category_may_be_deleted():
    assert category_delete_error(is_uncategorized=False, live_document_count=0) is None


@pytest.mark.parametrize("count", [1, 2, 130])
def test_a_category_with_live_documents_is_refused_as_not_empty(count):
    assert category_delete_error(is_uncategorized=False, live_document_count=count) == "category.not_empty"


@pytest.mark.parametrize("count", [0, 5])
def test_the_uncategorized_category_is_protected_whatever_it_holds(count):
    assert category_delete_error(is_uncategorized=True, live_document_count=count) == "category.protected"


def test_only_the_owner_may_delete_categories():
    assert p.can("owner", "categories.delete")
    assert not p.can("member", "categories.delete")
    assert not p.can(None, "categories.delete")
    assert "categories.delete" in p.OWNER_ONLY_ACTIONS and "categories.delete" not in p.MEMBER_ACTIONS
