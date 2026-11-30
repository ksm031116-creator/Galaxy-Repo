"""표 만들기(Alembic) 실행."""
from pathlib import Path

from alembic import command
from alembic.config import Config

BACKEND_DIR = Path(__file__).resolve().parents[4]


def upgrade_to_head(database_url: str | None = None) -> None:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    if database_url:
        cfg.attributes["url"] = database_url
    command.upgrade(cfg, "head")
