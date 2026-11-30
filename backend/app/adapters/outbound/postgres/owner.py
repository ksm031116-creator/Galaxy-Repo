"""소유자 한 줄 규칙 (설계 §10.1): 처음 켤 때 OWNER_LOGIN_ID 로 setup_pending 소유자를 만든다."""


def ensure_owner(conn, login_id: str) -> bool:
    """소유자가 없을 때만 만든다. 만들었으면 True. 이미 있으면 ID 가 달라도 건드리지 않는다."""
    cur = conn.execute(
        "INSERT INTO accounts (login_id, role, status) SELECT %s, 'owner', 'setup_pending' "
        "WHERE NOT EXISTS (SELECT 1 FROM accounts WHERE role = 'owner') ON CONFLICT DO NOTHING",
        (login_id,),
    )
    conn.commit()
    return cur.rowcount == 1
