"""자식 프로그램 진입점: python -m app.adapters.outbound.converters.child <형식> <파일>

결과는 표준 출력에 JSON 한 줄. 변환 라이브러리가 표준 출력에 찍는 글은 표준 오류로 돌린다.
"""
import json
import sys


def main(argv: list[str]) -> int:
    real_out = sys.stdout
    sys.stdout = sys.stderr
    fmt, path = argv[1], argv[2]
    name = argv[3] if len(argv) > 3 else path
    from app.adapters.outbound.converters import readers
    from app.application.ports.ingest import ConversionError

    try:
        if fmt == "pdf":
            md, note = readers.read_pdf(path)
            conv = "pymupdf4llm"
        elif fmt == "docx":
            md, note = readers.read_docx(path)
            conv = "python-docx"
        elif fmt == "hwpx":
            md, note = readers.read_hwpx(path)
            conv = "hwpx-reader"
        elif fmt in ("pptx", "xlsx"):
            from app.adapters.outbound.converters import office_readers

            md, note = (office_readers.read_pptx if fmt == "pptx" else office_readers.read_xlsx)(path)
            conv = "pptx-reader" if fmt == "pptx" else "xlsx-reader"
        elif fmt == "code":
            md, note, conv = readers.read_code(path, name), None, "code"
        elif fmt in ("md", "txt"):
            md, note, conv = readers.read_text(path), None, "text"
        else:
            raise ConversionError("convert.unsupported")
        payload = {"markdown": md, "converter": conv, "quality_note": note}
        code = 0
    except ConversionError as exc:
        payload, code = {"error": exc.code}, 3
    except MemoryError:
        payload, code = {"error": "convert.memory"}, 3
    real_out.write(json.dumps(payload, ensure_ascii=False))
    real_out.flush()
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv))
