"""FR110·FR111: 진짜 자식 프로그램으로 pptx·xlsx 변환. 데이터베이스는 쓰지 않는다."""
import pytest

from app.adapters.outbound.converters.subprocess_converter import SubprocessConverter
from app.adapters.outbound.system.process import SubprocessRunner
from app.application.ports.ingest import ConversionError
from tests import office_samples, samples


@pytest.fixture
def conv():
    return SubprocessConverter(SubprocessRunner())


def test_pptx_with_large_media_reads_only_xml(conv, tmp_path):
    p = tmp_path / "v.pptx"
    office_samples.make_pptx(str(p), [{"title": "영상 발표", "body": ["본문 글"]}], media_bytes=230 * 1024 * 1024)
    r = conv.convert(str(p), "v.pptx")  # 영상이 합계 200MB 를 넘어도 거절하지 않는다
    assert "## 슬라이드 1: 영상 발표" in r.markdown and "본문 글" in r.markdown


def test_xlsx_converts_in_child(conv, tmp_path):
    p = tmp_path / "t.xlsx"
    office_samples.make_xlsx(str(p), [{"name": "시트1", "rows": [["a", "b"], [1, 2]]}])
    assert "| 1 | 2 |" in conv.convert(str(p), "t.xlsx").markdown


def test_office_xml_bomb_rejected(conv, tmp_path):
    p = tmp_path / "bomb.xlsx"
    samples.make_zip_bomb(str(p), name="bomb.xlsx", size_each=60 * 1024 * 1024)
    with pytest.raises(ConversionError) as e:
        conv.convert(str(p), "bomb.xlsx")
    assert e.value.code == "convert.archive_too_large"


def test_encrypted_office_file_is_reported(conv, tmp_path):
    p = tmp_path / "locked.pptx"
    p.write_bytes(b"\xd0\xcf\x11\xe0" + b"\0" * 64)
    with pytest.raises(ConversionError) as e:
        conv.convert(str(p), "locked.pptx")
    assert e.value.code == "convert.encrypted"
