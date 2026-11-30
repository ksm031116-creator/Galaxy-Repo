"""바깥 프로그램 실행 기반 포트 (설계 §3.3 ProcessRunner). Claude 어댑터가 생성자로 받아 쓴다.

이름을 `CommandRunner`로 둔 것은 같은 날 다른 작업이 만드는 ProcessRunner와 파일이 겹치지 않게 하려는 것이다.
합친 뒤 하나로 정리할 수 있다.
"""
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class CommandResult:
    returncode: int | None  # 시간 제한으로 끝냈으면 None
    stdout: str
    stderr: str
    timed_out: bool
    duration_ms: int


class CommandRunner(Protocol):
    def run(
        self,
        argv: Sequence[str],
        *,
        stdin: str,
        env: Mapping[str, str],
        cwd: str,
        timeout_seconds: float,
    ) -> CommandResult: ...
