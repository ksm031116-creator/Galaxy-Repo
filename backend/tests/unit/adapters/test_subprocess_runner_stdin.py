"""공용 SubprocessRunner: Claude 어댑터가 쓰는 표준 입력·환경·폴더·시간 제한 (실제 python 프로그램으로)."""
import sys

from app.adapters.outbound.system.process import SubprocessRunner

PY = sys.executable


def test_passes_stdin_env_and_cwd(tmp_path):
    code = "import os,sys; print(sys.stdin.read(), os.environ.get('ONLY'), os.environ.get('SECRET'), os.getcwd())"
    r = SubprocessRunner().run([PY, "-c", code], timeout=10, env={"ONLY": "1"}, cwd=str(tmp_path),
                               stdin="입력".encode())
    assert r.returncode == 0 and not r.timed_out
    assert r.stdout.decode().split() == ["입력", "1", "None", str(tmp_path)]


def test_without_stdin_the_child_reads_nothing(tmp_path):
    r = SubprocessRunner().run([PY, "-c", "import sys; print(repr(sys.stdin.read()))"], timeout=10, env={},
                               cwd=str(tmp_path))
    assert r.stdout.decode().strip() == "''"


def test_timeout_kills_and_reports(tmp_path):
    r = SubprocessRunner().run([PY, "-c", "import time; time.sleep(5)"], timeout=0.5, env={}, cwd=str(tmp_path),
                               stdin=b"")
    assert r.timed_out


def test_missing_program_is_an_error_result(tmp_path):
    r = SubprocessRunner().run(["/no/such/program"], timeout=5, env={}, cwd=str(tmp_path), stdin=b"")
    assert r.returncode == 127 and not r.timed_out
