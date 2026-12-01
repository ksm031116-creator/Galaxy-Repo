"""Converter 구현: 변환은 매번 자식 프로그램으로 돌린다(설계 §7). 시간 180초, 메모리 2GB.

처음에는 60초·1GB 였다. 실제 논문 PDF 31개를 돌려 보니 3개가 1GB 에서 실패하고(2GB 에서는 모두 성공)
가장 오래 걸린 것이 80초여서 올렸다(BUGFIX_LOG 2026-12-01).
"""
import json
import os
import sys
import tempfile
import zipfile
from pathlib import Path

from app.application.ports.ingest import ConversionError, ConversionResult, ProcessRunner
from app.domain.file_rules import ZipEntry, detect_format, zip_is_safe, zip_xml_is_safe

TIMEOUT_SECONDS = 180
MEMORY_LIMIT_BYTES = 2 * 1024 * 1024 * 1024
NODE_HEAP_MB = 900
_OLE = b"\xd0\xcf\x11\xe0"
_BACKEND_ROOT = str(Path(__file__).resolve().parents[4])  # .../backend


class SubprocessConverter:
    def __init__(self, runner: ProcessRunner, kordoc_command: str = "kordoc", python: str | None = None,
                 timeout: float = TIMEOUT_SECONDS) -> None:
        self._runner = runner
        self._kordoc = kordoc_command
        self._python = python or sys.executable
        self._timeout = timeout

    def convert(self, path: str, file_name: str) -> ConversionResult:
        with open(path, "rb") as f:
            head = f.read(16)
        fmt = detect_format(file_name, head)
        if fmt is None:
            raise ConversionError("convert.unsupported")
        if fmt in ("pptx", "xlsx"):
            if head.startswith(_OLE):  # 암호를 건 OOXML 은 ZIP 이 아니라 OLE 상자에 담긴다
                raise ConversionError("convert.encrypted")
            _check_zip(path, xml_only=True)
        if fmt in ("docx", "hwpx"):
            _check_zip(path)
        if fmt == "hwp":
            return self._kordoc_convert(path, "convert.hwp_failed")
        if fmt == "hwpx":
            try:
                return self._kordoc_convert(path, "convert.hwpx_failed")
            except ConversionError as first:
                if first.code == "convert.timeout":
                    raise
                result = self._child(fmt, path)  # 직접 만든 작은 리더로 다시 시도
                return ConversionResult(result.markdown, result.converter, "hwpx.kordoc_failed_fallback")
        return self._child(fmt, path, file_name)

    def _child(self, fmt: str, path: str, file_name: str = "") -> ConversionResult:
        env = {"PATH": os.environ.get("PATH", ""), "PYTHONPATH": _BACKEND_ROOT, "HOME": tempfile.gettempdir()}
        res = self._runner.run(
            [self._python, "-m", "app.adapters.outbound.converters.child", fmt, path, file_name],
            timeout=self._timeout, memory_limit_bytes=MEMORY_LIMIT_BYTES, env=env, cwd=tempfile.gettempdir())
        if res.timed_out:
            raise ConversionError("convert.timeout")
        try:
            data = json.loads(res.stdout.decode("utf-8", "replace") or "{}")
        except json.JSONDecodeError:
            data = {}
        if res.returncode != 0 or "error" in data or "markdown" not in data:
            code = data.get("error")
            if code is None:  # 메모리 제한에 걸려 죽은 경우 등
                code = "convert.memory" if b"MemoryError" in res.stderr else "convert.failed"
            raise ConversionError(code, res.stderr.decode("utf-8", "replace")[-300:])
        return ConversionResult(_clean(data["markdown"]), data["converter"], data.get("quality_note"))

    def _kordoc_convert(self, path: str, failure_code: str) -> ConversionResult:
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "out.md")
            env = {"PATH": os.environ.get("PATH", ""), "HOME": tmp, "NODE_OPTIONS": f"--max-old-space-size={NODE_HEAP_MB}"}
            res = self._runner.run([self._kordoc, path, "-o", out], timeout=self._timeout, env=env, cwd=tmp)
            if res.timed_out:
                raise ConversionError("convert.timeout")
            text = ""
            if res.returncode == 0 and os.path.isfile(out):
                with open(out, encoding="utf-8", errors="replace") as f:
                    text = f.read()
        if not text.strip():
            raise ConversionError(failure_code, res.stderr.decode("utf-8", "replace")[-300:])
        return ConversionResult(_clean(text), "kordoc")


def _clean(text: str) -> str:
    return text.replace("\x00", "")


def _check_zip(path: str, xml_only: bool = False) -> None:
    """xml_only: 읽을 XML 항목의 합계만 센다(pptx·xlsx 의 큰 영상이 정상 파일을 막지 않도록)."""
    try:
        with zipfile.ZipFile(path) as zf:
            entries = [ZipEntry(size=i.file_size, name=i.filename) for i in zf.infolist()]
    except zipfile.BadZipFile as exc:
        raise ConversionError("convert.corrupt") from exc
    if not (zip_xml_is_safe(entries) if xml_only else zip_is_safe(entries)):
        raise ConversionError("convert.archive_too_large")
