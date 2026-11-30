"""CommandRunner의 subprocess 구현. 셸을 거치지 않고, 넘겨준 환경만으로, 정한 폴더에서 실행한다."""
import subprocess
import time
from collections.abc import Mapping, Sequence

from app.application.ports.command_runner import CommandResult


class SubprocessCommandRunner:
    def run(
        self,
        argv: Sequence[str],
        *,
        stdin: str,
        env: Mapping[str, str],
        cwd: str,
        timeout_seconds: float,
    ) -> CommandResult:
        started = time.monotonic()
        try:
            done = subprocess.run(  # noqa: S603 - 셸 없이 목록으로 실행
                list(argv),
                input=stdin,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=dict(env),
                cwd=cwd,
                timeout=timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:  # subprocess.run 이 자식을 끝낸다
            out = exc.stdout.decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
            err = exc.stderr.decode("utf-8", "replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
            return CommandResult(None, out, err, True, int((time.monotonic() - started) * 1000))
        except OSError as exc:  # 프로그램이 없음 등
            return CommandResult(127, "", str(exc), False, int((time.monotonic() - started) * 1000))
        return CommandResult(done.returncode, done.stdout, done.stderr, False, int((time.monotonic() - started) * 1000))
