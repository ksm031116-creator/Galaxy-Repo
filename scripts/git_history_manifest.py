#!/usr/bin/env python3
"""git 저장소의 파일별 이력을 가져오기 목록으로 바꾼다 (docs/IMPORT.md 7절).

    py -X utf8 scripts/git_history_manifest.py 저장소 --out 내보낼폴더 --category-root "학습 > 과목 > 과제"
                                               [--label 이름] [--max-versions 40] [--exclude 경로앞부분 ...]

- 저장소를 바꾸지 않는다(`git log`, `git show` 로 읽기만 한다). 커밋된 것만 본다: 작업 폴더의 파일, 무시된 파일(`.env` 등)은
  보지 않는다.
- HEAD 에 있는 파일마다, 그 파일을 바꾼 커밋들을 오래된 것부터 꺼내 버전 사슬 하나로 만든다(이름이 바뀐 것은 따라간다).
  버전의 시각은 커밋 시각, 메모는 "커밋 번호 7글자 + 커밋 제목"이다.
- 꺼낸 내용은 `내보낼폴더/blobs/` 에, 목록은 `내보낼폴더/manifest.json` 에 쓴다. 이 목록을 `import_folder.py` 에 준다.
- 문서(md, txt, pdf, docx, pptx, xlsx, hwp)는 마지막 버전을 AI 가 정리하고, 코드·설정 파일은 AI 정리 없이 분류 뿌리에 둔다.
- 아주 큰 파일(기본 300KB 넘는 버전이 있는 파일)은 이력 없이 마지막 버전만 넣는다. 버전마다 검색 색인을 다시 만들기 때문에,
  2MB 짜리 파일의 버전 15개가 다른 자료의 처리를 한 시간 넘게 막은 적이 있다(BUGFIX_LOG 2026-12-01).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

CODE = {"py", "js", "jsx", "ts", "tsx", "java", "kt", "c", "h", "cpp", "cs", "go", "rs", "rb", "php", "swift", "sql", "sh",
        "ps1", "json", "yaml", "yml", "toml", "ini", "xml", "html", "css", "scss", "ipynb", "log"}
DOCS = {"md", "markdown", "txt", "pdf", "docx", "pptx", "xlsx", "hwp", "hwpx"}
SKIP_NAMES = {"package-lock.json", "pnpm-lock.yaml", "yarn.lock", "poetry.lock", "uv.lock"}
SKIP_PARTS = ("/fixtures/", "/__snapshots__/", "/node_modules/", "/dist/", "/build/", "/.gradle/", "/gradle/wrapper/")
MAX_BLOB_BYTES = 2 * 1024 * 1024
TITLE_MAX, NOTE_MAX, NAME_MAX = 120, 200, 30


def git(repo: Path, *args: str) -> bytes:
    res = subprocess.run(["git", "-c", "core.quotepath=off", "-C", str(repo), *args], capture_output=True)
    if res.returncode != 0:
        raise RuntimeError(f"git {' '.join(args[:3])}: {res.stderr.decode('utf-8', 'replace')[:200]}")
    return res.stdout


def text(raw: bytes) -> str:
    return raw.decode("utf-8", "replace")


def wanted(path: str, excludes: list[str]) -> bool:
    name = path.rsplit("/", 1)[-1]
    ext = name.rsplit(".", 1)[-1].lower() if "." in name.lstrip(".") else ""
    if name.startswith(".") or name in SKIP_NAMES or name.endswith(".min.js"):
        return False
    if ext not in CODE and ext not in DOCS:
        return False
    padded = "/" + path
    if any(part in padded for part in SKIP_PARTS):
        return False
    return not any(path.startswith(prefix) for prefix in excludes)


def history(repo: Path, path: str) -> list[dict]:
    """그 파일을 바꾼 커밋들(오래된 것부터). 항목: commit, at, subject, path(그 커밋에서의 경로)."""
    out = text(git(repo, "log", "--follow", "--name-status", "--format=@@%H\t%aI\t%s", "--", path))
    commits: list[dict] = []
    current: dict | None = None
    for line in out.split("\n"):
        if line.startswith("@@"):
            sha, at, subject = (line[2:].split("\t", 2) + ["", ""])[:3]
            current = {"commit": sha, "at": at, "subject": subject, "path": path}
            commits.append(current)
        elif line and current is not None:
            parts = line.split("\t")
            if parts[0].startswith("D"):
                current["deleted"] = True
            else:
                current["path"] = parts[-1]  # 이름이 바뀐 커밋은 새 이름
    commits.reverse()
    return [c for c in commits if not c.get("deleted")]


def short(value: str, limit: int, keep_tail: bool = False) -> str:
    value = " ".join(value.split())
    if len(value) <= limit:
        return value
    return "…" + value[-(limit - 1):] if keep_tail else value[: limit - 1] + "…"


def main() -> int:
    parser = argparse.ArgumentParser(description="git 저장소의 파일별 이력을 가져오기 목록으로 바꾼다")
    parser.add_argument("repo", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--category-root", required=True, help='예: "학습 > 과목 > 과제". 4단계 미만이면 맨 위 폴더 이름을 한 단계 더 붙인다')
    parser.add_argument("--label", default=None, help="자료 제목 뒤에 붙일 저장소 이름(기본: 폴더 이름)")
    parser.add_argument("--max-versions", type=int, default=40, help="파일 하나에서 가져올 최근 버전 수")
    parser.add_argument("--max-depth", type=int, default=4, help="카테고리 최대 깊이")
    parser.add_argument("--max-history-kb", type=int, default=300, help="이보다 큰 버전이 있는 파일은 마지막 버전만 넣는다")
    parser.add_argument("--exclude", action="append", default=[], help="빼고 싶은 경로의 앞부분(여러 번 쓸 수 있다)")
    args = parser.parse_args()

    repo, out = args.repo.resolve(), args.out.resolve()
    label = args.label or repo.name
    blobs = out / "blobs"
    blobs.mkdir(parents=True, exist_ok=True)
    root_parts = [p.strip() for p in args.category_root.split(">") if p.strip()]
    files = [p for p in text(git(repo, "ls-files", "-z")).split("\0") if p and wanted(p, args.exclude)]

    items, n_versions, skipped = [], 0, {"큰 파일": 0, "빈 파일": 0, "오래된 버전 생략": 0, "커서 이력을 뺀 파일": 0}
    for index, path in enumerate(sorted(files)):
        name = path.rsplit("/", 1)[-1]
        ext = name.rsplit(".", 1)[-1].lower()
        versions, last_blob = [], None
        commits = history(repo, path)
        dropped = max(0, len(commits) - args.max_versions)
        skipped["오래된 버전 생략"] += dropped
        for n, c in enumerate(commits[dropped:]):
            try:
                blob_id = text(git(repo, "rev-parse", f"{c['commit']}:{c['path']}")).strip()
            except RuntimeError:
                continue  # 그 커밋에 파일이 없다(이름 추적이 어긋난 드문 경우)
            if blob_id == last_blob:
                continue  # 내용이 같은 커밋(권한만 바뀜 등)
            data = git(repo, "cat-file", "blob", blob_id)
            if len(data) > MAX_BLOB_BYTES:
                skipped["큰 파일"] += 1
                continue
            if not data.strip():
                skipped["빈 파일"] += 1
                continue
            last_blob = blob_id
            rel = f"blobs/{index:04d}/{n:03d}_{c['commit'][:7]}.{ext}"
            target = out / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            note = f"{c['commit'][:7]} {c['subject']}"
            if n == 0 and dropped:
                note = f"(이전 변경 {dropped}개 생략) " + note
            versions.append({"path": rel, "name": name, "authored_at": c["at"], "note": short(note, NOTE_MAX)})
        if not versions:
            continue
        if len(versions) > 1 and max((out / v["path"]).stat().st_size for v in versions) > args.max_history_kb * 1024:
            last = versions[-1]
            last["note"] = short(f"(파일이 커서 이전 변경 {len(versions) - 1}개 생략) " + last["note"], NOTE_MAX)
            for v in versions[:-1]:
                (out / v["path"]).unlink()
            versions = [last]
            skipped["커서 이력을 뺀 파일"] += 1
        top = path.split("/", 1)[0] if "/" in path else None
        parts = list(root_parts)
        if top and len(parts) < args.max_depth:
            parts.append(short(top, NAME_MAX))
        item = {"title": f"{label}:{path}", "doc_title": short(f"{path} ({label})", TITLE_MAX, keep_tail=True),
                "category_root": " > ".join(parts), "quiet": True, "no_guard": True, "versions": versions}
        if ext in CODE:
            item["analyze"] = False
        items.append(item)
        n_versions += len(versions)

    # 버전이 많은 파일부터 넣는다(이력이 풍부한 것이 먼저 보이게)
    items.sort(key=lambda it: -len(it["versions"]))
    manifest = {"base": str(out), "items": items}
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    with_ai = sum(1 for it in items if it.get("analyze") is not False)
    print(f"{label}: 파일 {len(items)}개, 버전 {n_versions}개 (AI 가 정리할 문서 {with_ai}개) -> {out / 'manifest.json'}")
    print("   뺀 것:", skipped, "| 버전이 많은 파일:", ", ".join(f"{it['title'].split(':', 1)[1].rsplit('/', 1)[-1]}:{len(it['versions'])}" for it in items[:6]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
