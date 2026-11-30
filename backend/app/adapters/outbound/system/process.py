"""바깥 프로그램 실행(ProcessRunner). 시간 제한을 넘으면 끝내고, 메모리 제한(주소 공간)을 건다."""
import os
import subprocess

from app.application.ports.ingest import ProcessResult

_OUTPUT_LIMIT = 50 * 1024 * 1024


class SubprocessRunner:
    def run(self, args: list[str], *, timeout: float, memory_limit_bytes: int | None = None,
            env: dict[str, str] | None = None, cwd: str | None = None,
            stdin: bytes | None = None) -> ProcessResult:
        preexec = _limit_memory(memory_limit_bytes) if memory_limit_bytes and os.name == "posix" else None
        try:
            proc = subprocess.Popen(
                args, stdin=subprocess.DEVNULL if stdin is None else subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                env=env if env is not None else {"PATH": os.environ.get("PATH", "")}, cwd=cwd,
                preexec_fn=preexec, start_new_session=os.name == "posix",
            )
        except OSError as exc:  # 프로그램이 없다 등
            return ProcessResult(127, b"", str(exc).encode())
        try:
            out, err = proc.communicate(input=stdin, timeout=timeout)
        except subprocess.TimeoutExpired:
            _kill(proc)
            out, err = proc.communicate()
            return ProcessResult(proc.returncode, out[:_OUTPUT_LIMIT], err[-4000:], timed_out=True)
        return ProcessResult(proc.returncode, out[:_OUTPUT_LIMIT], err[-4000:])


def _kill(proc: subprocess.Popen) -> None:
    try:
        if os.name == "posix":
            os.killpg(proc.pid, 9)
        else:
            proc.kill()
    except ProcessLookupError:
        pass


def _limit_memory(limit: int):
    def apply() -> None:
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))

    return apply
