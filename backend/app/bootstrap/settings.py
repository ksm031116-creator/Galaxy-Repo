"""설정 읽기. 환경변수 한 묶음을 받아 값 객체로 만든다. 비밀 값은 담지 않는다."""
from collections.abc import Mapping
from urllib.parse import quote
from dataclasses import dataclass, field

from app.domain.request_guard import GuardPolicy

REQUIRED_HEADER_VALUE = "galaxy-archive"
FORBIDDEN_AI_ENV = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")


@dataclass(frozen=True)
class Settings:
    database_url: str = field(repr=False)
    owner_login_id: str
    public_port: int
    dev_allowed_origins: frozenset[str]
    frontend_dist: str | None
    originals_dir: str
    models_dir: str
    claude_token_present: bool  # 값은 보관하지 않고 있는지만 안다
    forbidden_ai_env: tuple[str, ...]  # 있으면 안 되는 환경변수의 "이름"만

    def guard_policy(self) -> GuardPolicy:
        port = self.public_port
        return GuardPolicy(
            allowed_hosts=frozenset({f"127.0.0.1:{port}", f"localhost:{port}"}),
            extra_origins=self.dev_allowed_origins,
            required_header_value=REQUIRED_HEADER_VALUE,
        )


def load_settings(env: Mapping[str, str]) -> Settings:
    def get(key: str, default: str = "") -> str:
        return (env.get(key) or "").strip() or default

    # 사용자와 비밀번호는 퍼센트 인코딩한다. "@"나 "/"가 든 비밀번호가 다른 호스트로 붙지 않게(코드 리뷰).
    database_url = get("DATABASE_URL") or "postgresql://{u}:{p}@{h}:5432/{d}".format(
        u=quote(get("POSTGRES_USER", "galaxy"), safe=""),
        p=quote(get("POSTGRES_PASSWORD", "galaxy-local"), safe=""),
        h=get("POSTGRES_HOST", "db"),
        d=get("POSTGRES_DB", "galaxy"),
    )
    origins = frozenset(o.strip() for o in get("DEV_ALLOWED_ORIGINS").split(",") if o.strip())
    return Settings(
        database_url=database_url,
        owner_login_id=get("OWNER_LOGIN_ID", "owner"),
        public_port=int(get("API_PUBLIC_PORT", "8000")),
        dev_allowed_origins=origins,
        frontend_dist=get("FRONTEND_DIST") or None,
        originals_dir=get("ORIGINALS_DIR", "/data/originals"),
        models_dir=get("MODELS_DIR", "/data/models"),
        claude_token_present=bool(get("CLAUDE_CODE_OAUTH_TOKEN")),
        forbidden_ai_env=tuple(k for k in FORBIDDEN_AI_ENV if get(k)),
    )
