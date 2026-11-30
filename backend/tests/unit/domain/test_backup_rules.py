from datetime import datetime, timezone

import pytest

from app.domain.backup_rules import backup_name, is_allowed_member, is_backup_name, member_for_hash

H = "ab" + "0" * 62


def test_backup_name_format_and_collision():
    t = datetime(2026, 12, 1, 1, 30, 59, tzinfo=timezone.utc)
    assert backup_name(t) == "backup-20261201-0130.tar.gz"
    assert backup_name(t, {"backup-20261201-0130.tar.gz"}) == "backup-20261201-0130-2.tar.gz"
    assert backup_name(t, {"backup-20261201-0130.tar.gz", "backup-20261201-0130-2.tar.gz"}).endswith("-3.tar.gz")


@pytest.mark.parametrize("name,ok", [
    ("backup-20261201-0130.tar.gz", True), ("backup-20261201-0130-2.tar.gz", True),
    (".tmp-backup-20261201-0130.tar.gz", False), ("backup.tar.gz", False), ("../backup-20261201-0130.tar.gz", False),
    ("backup-20261201-0130.tar.gz.part", False),
])
def test_is_backup_name(name, ok):
    assert is_backup_name(name) is ok


@pytest.mark.parametrize("name,ok", [
    ("db.pgdump", True), ("manifest.json", True), (member_for_hash(H), True),
    (".env", False), ("claude-home/.credentials.json", False), ("models/x.onnx", False),
    ("originals/../../etc/passwd", False), ("/etc/passwd", False), ("originals/ab/short", False),
    ("originals/zz/" + "z" * 64, False), ("db.pgdump/../.env", False), ("originals/ab/" + H + "/x", False),
])
def test_allowed_members_are_a_closed_list(name, ok):
    assert is_allowed_member(name) is ok
