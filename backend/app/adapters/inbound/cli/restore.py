"""백업 복원 명령 (FR73). 실행: python -m app.adapters.inbound.cli restore <묶음 이름 또는 경로> [--yes]

복원은 화면에서 하지 않는다. 백업 뒤에 생긴 자료·계정·변경 로그가 사라지므로 경고를 보여 주고 확인을 받는다.
"""
from collections.abc import Callable

from app.application.errors import AppError

WARNING = (
    "경고: 복원하면 이 백업을 만든 뒤에 생긴 자료, 계정, 변경 로그가 모두 사라지고,\n"
    "원본 파일도 백업 때의 상태로 돌아갑니다. 되돌릴 수 없습니다.\n"
    "복원 전에 worker 를 멈추세요: docker compose stop worker"
)
USAGE = "usage: python -m app.adapters.inbound.cli restore <archive> [--yes]"


def run(args: list[str], service, *, ask: Callable[[str], str] = input, out: Callable[[str], None] = print) -> int:
    names = [a for a in args if not a.startswith("--")]
    flags = [a for a in args if a.startswith("--")]
    if len(names) != 1 or set(flags) - {"--yes"}:
        out(USAGE)
        return 64
    out(WARNING)
    if "--yes" not in flags and ask("계속하려면 restore 라고 입력하세요: ").strip() != "restore":
        out("취소했습니다. 아무것도 바꾸지 않았습니다.")
        return 1
    try:
        result = service.restore(names[0])
    except AppError as exc:
        out(f"복원하지 못했습니다: {exc.code} (데이터베이스는 바뀌지 않았습니다)")
        return 2
    out(f"복원했습니다: {result.name} (원본 파일 {result.original_files}개). 이제 docker compose start worker 를 하세요.")
    return 0
