"""코드·설정 파일을 글로 받는 규칙 (FR104). 표준 라이브러리만 쓴다.

변환 결과는 언어 이름이 붙은 코드 울타리 하나다(.ipynb 는 Markdown 칸은 그대로, 코드 칸은 울타리).
"""
from __future__ import annotations

import json
import re

LANGUAGES = {
    "py": "python", "js": "javascript", "jsx": "jsx", "ts": "typescript", "tsx": "tsx", "java": "java",
    "kt": "kotlin", "c": "c", "h": "c", "cpp": "cpp", "cs": "csharp", "go": "go", "rs": "rust", "rb": "ruby",
    "php": "php", "swift": "swift", "sql": "sql", "sh": "bash", "ps1": "powershell", "json": "json",
    "yaml": "yaml", "yml": "yaml", "toml": "toml", "ini": "ini", "xml": "xml", "html": "html", "css": "css",
    "scss": "scss", "ipynb": "python", "log": "log",
}


def extension(file_name: str) -> str:
    return file_name.rpartition(".")[2].lower() if "." in file_name else ""


def language_for(file_name: str | None) -> str | None:
    return LANGUAGES.get(extension(file_name or ""))


def is_code_file(file_name: str) -> bool:
    return extension(file_name) in LANGUAGES


def decode_text(raw: bytes) -> str:
    """UTF-8(BOM 허용)을 먼저, 안 되면 CP949. 둘 다 안 되면 ValueError."""
    for enc in ("utf-8-sig", "cp949"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ValueError("unknown text encoding")


def fence(text: str, language: str) -> str:
    longest = max((len(m) for m in re.findall(r"`+", text)), default=0)
    ticks = "`" * max(3, longest + 1)
    body = text if text.endswith("\n") or not text else text + "\n"
    return f"{ticks}{language}\n{body}{ticks}\n"


_FENCE_OPEN = re.compile(r"^(`{3,})[^`\s]*$")


def unfence(markdown: str | None) -> str | None:
    """`fence` 가 만든 "코드 울타리 하나"면 안의 코드를 돌려준다. 그 모양이 아니면 None.

    차이 보기가 코드 파일의 줄 수와 줄 번호를 실제 파일과 같게 세는 데 쓴다(울타리 두 줄을 빼고 견준다).
    """
    if not markdown:
        return None
    lines = markdown.split("\n")
    if lines[-1] == "":
        lines.pop()
    if len(lines) < 2:
        return None
    opening = _FENCE_OPEN.match(lines[0])
    if opening is None or lines[-1] != opening.group(1):
        return None
    inner = lines[1:-1]
    if any(opening.group(1) in line for line in inner):  # 안에서 울타리가 닫히면 코드 하나가 아니다
        return None
    return "".join(line + "\n" for line in inner)


def _source(cell: dict) -> str:
    src = cell.get("source", "")
    return "".join(src) if isinstance(src, list) else str(src)


def notebook_to_markdown(text: str) -> str:
    """Markdown 칸과 코드 칸의 글만 모은다(출력과 그림은 버린다). 형식이 맞지 않으면 ValueError."""
    try:
        data = json.loads(text)
        cells = data["cells"]
        meta = data.get("metadata") or {}
        language = ((meta.get("language_info") or {}).get("name") or (meta.get("kernelspec") or {}).get("language")
                    or "python")
        blocks = []
        for cell in cells:
            body = _source(cell)
            if cell.get("cell_type") == "markdown":
                blocks.append(body.rstrip("\n"))
            elif cell.get("cell_type") == "code":
                blocks.append(fence(body, str(language)).rstrip("\n"))
    except (json.JSONDecodeError, KeyError, TypeError, AttributeError) as exc:
        raise ValueError("not a notebook") from exc
    return "\n\n".join(b for b in blocks if b.strip()) + "\n"


def code_to_markdown(file_name: str, text: str) -> str:
    ext = extension(file_name)
    if ext == "ipynb":
        return notebook_to_markdown(text)
    return fence(text, LANGUAGES[ext])
