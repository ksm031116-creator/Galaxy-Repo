"""데이터베이스 준비: 표 만들기와 소유자 한 줄. 조립 단계에서만 쓴다."""
import psycopg

from app.adapters.outbound.postgres.migrate import upgrade_to_head
from app.adapters.outbound.postgres.owner import ensure_owner
from app.bootstrap.settings import Settings


def prepare_database(settings: Settings) -> bool:
    """표를 최신으로 만들고 소유자 줄을 보장한다. 소유자 줄을 새로 만들었으면 True."""
    upgrade_to_head(settings.database_url)
    with psycopg.connect(settings.database_url, connect_timeout=5) as conn:
        return ensure_owner(conn, settings.owner_login_id)
