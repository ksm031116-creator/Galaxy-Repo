"""FR55 권한 표: 팀원은 소유자와 같은 기능, 관리 기능과 완전 삭제만 소유자."""
import pytest

from app.domain import permissions as p


@pytest.mark.parametrize("action", sorted(p.MEMBER_ACTIONS))
def test_member_and_owner_can_use_member_actions(action):
    assert p.can("member", action) and p.can("owner", action)


@pytest.mark.parametrize("action", sorted(p.OWNER_ONLY_ACTIONS))
def test_owner_only_actions_are_refused_to_members(action):
    assert p.can("owner", action) and not p.can("member", action)


def test_member_set_covers_the_everyday_features_and_owner_set_the_admin_ones():
    assert {"documents.upload", "documents.edit", "documents.delete", "documents.restore", "search.use",
            "ai.answer", "audit.read", "trash.read"} <= p.MEMBER_ACTIONS
    assert {"accounts.manage", "documents.purge"} <= p.OWNER_ONLY_ACTIONS
    assert not p.MEMBER_ACTIONS & p.OWNER_ONLY_ACTIONS


def test_unknown_action_and_role_fail_closed():
    assert not p.can("owner", "nothing.here") and not p.can("member", "nothing.here")
    assert not p.can(None, "documents.upload") and not p.can("stranger", "documents.upload")
