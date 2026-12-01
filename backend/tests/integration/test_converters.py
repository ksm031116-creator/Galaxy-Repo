"""실제 파일 변환(FR03): 자식 프로그램, 시간·메모리 제한, 압축 폭탄, kordoc. 데이터베이스는 쓰지 않는다."""
import shutil
import sys

import pytest

from app.adapters.outbound.converters.subprocess_converter import SubprocessConverter
from app.adapters.outbound.system.process import SubprocessRunner
from app.application.ports.ingest import ConversionError
from tests import samples


@pytest.fixture
def conv():
    return SubprocessConverter(SubprocessRunner())


def test_pdf(conv, tmp_path):
    p = tmp_path / "a.pdf"
    samples.make_pdf(str(p))
    r = conv.convert(str(p), "a.pdf")
    assert r.converter == "pymupdf4llm" and "브랜드" in r.markdown and "Brand case study" in r.markdown


def test_pdf_without_text_is_marked_scanned(conv, tmp_path):
    p = tmp_path / "b.pdf"
    samples.make_blank_pdf(str(p))
    r = conv.convert(str(p), "b.pdf")
    assert r.markdown == "" and r.quality_note == "convert.scanned"


def test_broken_pdf(conv, tmp_path):
    p = tmp_path / "c.pdf"
    p.write_bytes(b"%PDF-1.4 this is not really a pdf")
    with pytest.raises(ConversionError) as e:
        conv.convert(str(p), "c.pdf")
    assert e.value.code in ("convert.corrupt", "convert.failed")


def test_docx_headings_lists_tables(conv, tmp_path):
    p = tmp_path / "a.docx"
    samples.make_docx(str(p))
    md = conv.convert(str(p), "a.docx").markdown
    assert md.startswith("# 브랜드 리뉴얼") and "## 사례" in md and "- 항목 하나" in md
    assert "| 이름 | 값 |" in md and "| 색상 | 파랑 |" in md


def test_markdown_and_text(conv, tmp_path):
    p = tmp_path / "a.md"
    p.write_text("# 제목\n\n본문", encoding="utf-8")
    assert conv.convert(str(p), "a.md").markdown == "# 제목\n\n본문"
    t = tmp_path / "b.txt"
    t.write_bytes("한글 텍스트".encode("cp949"))
    assert conv.convert(str(t), "b.txt").markdown == "한글 텍스트"


def test_undecodable_text(conv, tmp_path):
    t = tmp_path / "bad.txt"
    t.write_bytes(b"\xff\xfe\xfa\x81\x00\xff")
    with pytest.raises(ConversionError) as e:
        conv.convert(str(t), "bad.txt")
    assert e.value.code == "convert.encoding"


def test_wrong_extension_is_unsupported(conv, tmp_path):
    p = tmp_path / "fake.pdf"
    p.write_text("hello")
    with pytest.raises(ConversionError) as e:
        conv.convert(str(p), "fake.pdf")
    assert e.value.code == "convert.unsupported"


def test_zip_bomb_rejected_before_unpacking(conv, tmp_path):
    p = tmp_path / "bomb.docx"
    samples.make_zip_bomb(str(p), size_each=210 * 1024 * 1024)
    with pytest.raises(ConversionError) as e:
        conv.convert(str(p), "bomb.docx")
    assert e.value.code == "convert.archive_too_large"


def test_hwpx_via_kordoc_or_fallback(tmp_path):
    p = tmp_path / "a.hwpx"
    samples.make_hwpx(str(p))
    r = SubprocessConverter(SubprocessRunner()).convert(str(p), "a.hwpx")
    assert "두 번째 문단" in r.markdown and "한글 문서 첫 문단" in r.markdown
    print("HWPX converter used:", r.converter, r.quality_note)


def test_hwpx_fallback_reader_when_kordoc_fails(tmp_path):
    p = tmp_path / "a.hwpx"
    samples.make_hwpx(str(p))
    r = SubprocessConverter(SubprocessRunner(), kordoc_command="/nonexistent/kordoc").convert(str(p), "a.hwpx")
    assert r.converter == "hwpx-reader" and r.quality_note == "hwpx.kordoc_failed_fallback"
    assert "두 번째 문단" in r.markdown and "표머리" in r.markdown
    assert r.markdown.count("표머리") == 1  # 표 칸 글자가 바깥 문단에 다시 모이지 않는다


def test_hwp_failure_is_convert_failed_code(tmp_path):
    p = tmp_path / "a.hwp"
    p.write_bytes(b"\xd0\xcf\x11\xe0" + b"\x00" * 600)  # 열 수 없는 가짜 HWP
    with pytest.raises(ConversionError) as e:
        SubprocessConverter(SubprocessRunner()).convert(str(p), "a.hwp")
    assert e.value.code == "convert.hwp_failed"


def test_hwp_without_kordoc_is_convert_failed_code(tmp_path):
    p = tmp_path / "a.hwp"
    p.write_bytes(b"\xd0\xcf\x11\xe0" + b"\x00" * 600)
    with pytest.raises(ConversionError) as e:
        SubprocessConverter(SubprocessRunner(), kordoc_command="/nonexistent/kordoc").convert(str(p), "a.hwp")
    assert e.value.code == "convert.hwp_failed"


def test_timeout_kills_child(tmp_path):
    p = tmp_path / "a.md"
    p.write_text("x")
    slow = SubprocessRunner()

    class Slow(SubprocessConverter):
        def _child(self, fmt, path, file_name=""):  # 자식 대신 오래 걸리는 프로그램을 돌려 시간 제한을 확인한다
            res = self._runner.run([sys.executable, "-c", "import time; time.sleep(30)"], timeout=1)
            assert res.timed_out
            raise ConversionError("convert.timeout")

    with pytest.raises(ConversionError) as e:
        Slow(slow).convert(str(p), "a.md")
    assert e.value.code == "convert.timeout"


def test_memory_limit_stops_runaway_child():
    res = SubprocessRunner().run(
        [sys.executable, "-c", "x = bytearray(600 * 1024 * 1024); print('allocated')"],
        timeout=20, memory_limit_bytes=300 * 1024 * 1024)
    assert res.returncode != 0 and b"allocated" not in res.stdout


def test_kordoc_is_installed():
    assert shutil.which("kordoc"), "kordoc command is missing from the image"
