"""SubprocessCommandRunner: 표준 입력, 환경, 폴더, 시간 제한 (실제 python 프로그램으로 확인)."""
import sys

from app.adapters.outbound.system.command_runner import SubprocessCommandRunner

PY = sys.executable


def test_passes_stdin_env_and_cwd(tmp_path):
    code = "import os,sys; print(sys.stdin.read(), os.environ.get('ONLY'), os.environ.get('SECRET'), os.getcwd())"
    r = SubprocessCommandRunner().run([PY, "-c", code], stdin="입력", env={"ONLY": "1"}, cwd=str(tmp_path),
                                      timeout_seconds=10)
    assert r.returncode == 0 and not r.timed_out
    assert r.stdout.split() == ["입력", "1", "None", str(tmp_path)]


def test_timeout_kills_and_reports(tmp_path):
    r = SubprocessCommandRunner().run([PY, "-c", "import time; time.sleep(5)"], stdin="", env={},
                                      cwd=str(tmp_path), timeout_seconds=0.5)
    assert r.timed_out and r.returncode is None


def test_missing_program_is_an_error_result(tmp_path):
    r = SubprocessCommandRunner().run(["/no/such/program"], stdin="", env={}, cwd=str(tmp_path), timeout_seconds=5)
    assert r.returncode == 127 and not r.timed_out
