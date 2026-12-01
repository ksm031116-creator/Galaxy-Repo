#!/usr/bin/env python3
"""가져오기 목록대로 파일과 버전 사슬을 서버에 올린다 (FR115, docs/IMPORT.md 4절).

    py -X utf8 scripts/import_folder.py 목록.json [--base-url http://127.0.0.1:8000] [--state 상태.json]
                                                  [--dry-run] [--limit N] [--no-analyze]

- 표준 라이브러리만 쓴다. 서버에는 HTTP 로만 말한다(단일 소유자 모드).
- 목록(JSON): {"base": "기준 폴더", "items": [ 항목, ... ]}
    파일 하나:  {"path": "하위/경로.md"}                      (선택: "authored_at", "note")
    버전 사슬:  {"title": "이름", "versions": [ {"path": ...}, {"path": ...}, ... ]}   (앞이 오래된 것)
  항목에 더 적을 수 있는 것(파일 하나와 사슬 모두):
    "category_root": "학습 > 과목"   AI 가 이 경로 아래에서만 분류한다(없으면 만든다)
    "doc_title": "보일 제목"          파일 이름 대신 쓸 제목
    "analyze": false                 AI 정리를 하지 않는다(뿌리 카테고리에 그대로 둔다)
  버전마다 "name" 을 적으면 그 이름으로 올린다(git 에서 꺼낸 임시 파일에 원래 파일 이름을 붙일 때 쓴다).
- 파일마다 authored_at 은 따로 적지 않으면 파일을 고친 시각, note 는 기준 폴더에서 본 경로다.
- 사슬은 첫 파일을 올리고 변환이 끝나면 다음 파일을 "새 버전"으로 올린다. 마지막 버전만 AI 가 정리한다.
- 상태 파일에 끝난 항목을 적어 두어, 다시 돌리면 끝난 것은 건너뛴다. 목록·상태 파일에는 실제 경로가 들어가므로
  저장소에 넣지 않는다.
"""
from __future__ import annotations

import argparse
import http.client
import json
import os
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlsplit

REQUESTED_WITH = "galaxy-archive"
BUSY = {"queued", "converting", "indexing"}
NOTE_MAX = 200
CHUNK = 1 << 20


def iso_local(ts: float) -> str:
    """파일을 고친 시각을 이 컴퓨터의 시간대가 붙은 ISO 8601 로."""
    return datetime.fromtimestamp(ts, timezone.utc).astimezone().replace(microsecond=0).isoformat()


def short_note(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= NOTE_MAX else "…" + text[-(NOTE_MAX - 1):]


class Server:
    def __init__(self, base_url: str) -> None:
        parts = urlsplit(base_url)
        self.host, self.port = parts.hostname or "127.0.0.1", parts.port or 80
        self.origin = f"{parts.scheme}://{parts.netloc}"

    def _headers(self, extra: dict | None = None) -> dict:
        headers = {"X-Requested-With": REQUESTED_WITH, "Origin": self.origin, "Accept": "application/json"}
        headers.update(extra or {})
        return headers

    def get(self, path: str) -> tuple[int, object]:
        conn = http.client.HTTPConnection(self.host, self.port, timeout=120)
        try:
            conn.request("GET", path, headers=self._headers())
            res = conn.getresponse()
            return res.status, _json(res.read())
        finally:
            conn.close()

    def post_json(self, path: str, body: dict) -> tuple[int, object]:
        data = json.dumps(body).encode("utf-8")
        conn = http.client.HTTPConnection(self.host, self.port, timeout=120)
        try:
            conn.request("POST", path, body=data, headers=self._headers({"Content-Type": "application/json"}))
            res = conn.getresponse()
            return res.status, _json(res.read())
        finally:
            conn.close()

    def upload(self, path: str, field: str, file: Path, fields: dict[str, str],
               name: str | None = None) -> tuple[int, object]:
        """파일을 메모리에 다 올리지 않고 조각으로 보낸다(100MB 넘는 발표 자료가 있다)."""
        boundary = "----galaxyimport" + uuid.uuid4().hex
        head = b""
        for key, value in fields.items():  # 주의: 매개변수 name(올릴 파일 이름)과 겹치지 않게 key 로 쓴다
            head += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{key}\"\r\n\r\n{value}\r\n").encode("utf-8")
        # 파일 이름은 브라우저처럼 UTF-8 그대로 보낸다(따옴표와 줄바꿈만 바꾼다)
        safe_name = (name or file.name).replace('"', "%22").replace("\r", " ").replace("\n", " ")
        head += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{field}\"; filename=\"{safe_name}\"\r\n"
                 f"Content-Type: application/octet-stream\r\n\r\n").encode("utf-8")
        tail = f"\r\n--{boundary}--\r\n".encode("utf-8")
        size = file.stat().st_size
        conn = http.client.HTTPConnection(self.host, self.port, timeout=900)
        try:
            conn.putrequest("POST", path)
            for key, value in self._headers({"Content-Type": f"multipart/form-data; boundary={boundary}",
                                             "Content-Length": str(len(head) + size + len(tail))}).items():
                conn.putheader(key, value)
            conn.endheaders()
            conn.send(head)
            with open(file, "rb") as fh:
                for chunk in iter(lambda: fh.read(CHUNK), b""):
                    conn.send(chunk)
            conn.send(tail)
            res = conn.getresponse()
            return res.status, _json(res.read())
        finally:
            conn.close()


def _json(raw: bytes) -> object:
    try:
        return json.loads(raw) if raw else None
    except ValueError:
        return {"raw": raw[:300].decode("utf-8", "replace")}


def error_code(body: object) -> str | None:
    if isinstance(body, dict) and isinstance(body.get("error"), dict):
        return body["error"].get("code")
    return None


class Importer:
    def __init__(self, server: Server, base: Path, state_path: Path, *, dry_run: bool, analyze_last: bool) -> None:
        self.server, self.base, self.state_path = server, base, state_path
        self.dry_run, self.analyze_last = dry_run, analyze_last
        self.state: dict = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
        self.existing: set[tuple[str, int]] = set()
        self.counts: dict[str, int] = {}
        self.versions_done = 0

    # ---- 준비
    def load_existing(self) -> None:
        """이미 있는 자료의 (원본 이름, 크기). 상태 파일이 없어도 사슬을 두 번 넣지 않게 하는 안전장치다."""
        cursor = None
        while True:
            status, body = self.server.get("/api/documents?limit=200" + (f"&cursor={quote(cursor)}" if cursor else ""))
            if status != 200 or not isinstance(body, dict):
                raise SystemExit(f"서버에서 자료 목록을 읽지 못했습니다: {status} {body}")
            for d in body.get("items", []):
                if d.get("original_name"):
                    self.existing.add((d["original_name"], d.get("size_bytes") or 0))
            cursor = body.get("next_cursor")
            if not cursor:
                return

    # ---- 공통
    def _meta(self, entry: dict) -> tuple[Path, dict[str, str]]:
        file = self.base / entry["path"]
        authored = entry.get("authored_at") or iso_local(file.stat().st_mtime)
        note = short_note(entry.get("note") or entry["path"])
        return file, {"authored_at": authored, "note": note}

    @staticmethod
    def _first_fields(item: dict) -> dict[str, str]:
        """자료를 처음 만들 때만 붙이는 것: 분류 뿌리와 제목."""
        extra = {}
        if item.get("category_root"):
            extra["category_root"] = item["category_root"]
        if item.get("doc_title"):
            extra["title"] = item["doc_title"][:120]
        return extra

    def _count(self, key: str) -> None:
        self.counts[key] = self.counts.get(key, 0) + 1

    def _save(self, key: str, value: dict) -> None:
        self.state[key] = value
        if not self.dry_run:
            self.state_path.write_text(json.dumps(self.state, ensure_ascii=False, indent=1), encoding="utf-8")

    def _wait(self, doc_id: int, limit: float = 7200.0) -> str:
        started = time.time()
        while True:
            status, body = self.server.get(f"/api/documents/{doc_id}")
            state = body.get("status") if status == 200 and isinstance(body, dict) else None
            if state and state not in BUSY:
                return state
            if time.time() - started > limit:
                return state or f"http {status}"
            time.sleep(0.4)

    def _upload_new(self, file: Path, fields: dict[str, str], name: str | None = None) -> tuple[str, int | None, str | None]:
        status, body = self.server.upload("/api/documents/files", "files", file, fields, name)
        if status != 200 or not isinstance(body, dict) or not body.get("items"):
            return "error", None, error_code(body) or f"http {status}"
        item = body["items"][0]
        doc = item.get("document") or {}
        return item.get("result") or "error", doc.get("id"), item.get("error_code")

    # ---- 항목
    def single(self, entry: dict) -> None:
        key = entry["path"]
        if self.state.get(key, {}).get("done"):
            return self._count("이미 끝남")
        file, fields = self._meta(entry)
        if not file.is_file():
            print(f"  ! 파일 없음: {key}")
            return self._count("파일 없음")
        if not self.analyze_last or entry.get("analyze") is False:
            fields["analyze"] = "false"
        fields.update(self._first_fields(entry))
        if self.dry_run:
            print(f"  [미리보기] {fields['authored_at'][:16]}  {key}  {fields.get('category_root', '')}")
            return self._count("미리보기")
        result, doc_id, code = self._upload_new(file, fields, entry.get("name"))
        print(f"  {result:<9} {key}" + (f"  ({code})" if code else "") + (f"  -> 자료 {doc_id}" if doc_id else ""))
        self._count(result)
        self._save(key, {"done": result in ("created", "duplicate", "in_trash"), "result": result, "document_id": doc_id,
                         "error_code": code})

    def chain(self, entry: dict) -> None:
        title, versions = entry["title"], entry["versions"]
        key = "chain:" + title + ":" + versions[0]["path"]
        if self.state.get(key, {}).get("done"):
            return self._count("이미 끝남(사슬)")
        files = [self._meta(v) for v in versions]
        missing = [v["path"] for v, (f, _) in zip(versions, files) if not f.is_file()]
        if missing:
            print(f"  ! 사슬 '{title}' 파일 없음: {missing}")
            return self._count("파일 없음")
        last_file = files[-1][0]
        last_name = versions[-1].get("name") or last_file.name
        quiet = bool(entry.get("quiet"))  # 버전이 아주 많은 가져오기(git)에서는 사슬마다 한 줄만 찍는다
        if (last_name, last_file.stat().st_size) in self.existing and key not in self.state and not entry.get("no_guard"):
            print(f"  이미 있음  사슬 '{title}' (마지막 버전 {last_name} 이 서버에 있습니다)")
            self._save(key, {"done": True, "result": "already_present"})
            return self._count("이미 있음(사슬)")
        if not quiet:
            print(f"  사슬 '{title}' — 버전 {len(files)}개")
        if self.dry_run:
            for v, (_, fields) in zip(versions, files):
                print(f"    [미리보기] {fields['authored_at'][:16]}  {v['path']}")
            return self._count("미리보기(사슬)")

        steps: list[dict] = self.state.get(key, {}).get("steps", [])
        doc_id = self.state.get(key, {}).get("document_id")
        for index, (v, (file, fields)) in enumerate(zip(versions, files)):
            if index < len(steps):
                continue  # 지난번에 여기까지 했다
            is_last = index == len(files) - 1
            if not (is_last and self.analyze_last) or entry.get("analyze") is False:
                fields = {**fields, "analyze": "false"}
            if doc_id is None:
                result, doc_id, code = self._upload_new(file, {**fields, **self._first_fields(entry)}, v.get("name"))
                if result == "duplicate" and doc_id is not None and self._is_ours(doc_id, entry, v, file):
                    outcome = "adopted"  # 지난번에 첫 버전을 올린 직후 끊긴 사슬이다. 그 자료에 이어서 올린다
                elif result != "created":
                    print(f"    ! 첫 버전을 새로 만들지 못함: {result} {code or ''} — 이 사슬은 건너뜁니다 ({title})")
                    self._save(key, {"done": result in ("duplicate", "in_trash"), "result": f"first:{result}",
                                     "document_id": doc_id, "error_code": code})
                    return self._count("사슬 건너뜀")
                else:
                    outcome = "created"
                # 변환을 기다리는 동안 끊겨도 이어받을 수 있게, 자료 번호를 바로 적어 둔다
                self._save(key, {"done": False, "document_id": doc_id, "steps": steps})
            else:
                outcome = self._revise(doc_id, file, fields, v.get("name"))
            state = self._wait(doc_id)
            if not quiet:
                print(f"    {index + 1:>2}/{len(files)} {outcome:<10} {fields['authored_at'][:16]}  {v.get('name') or file.name}  [{state}]")
            steps.append({"path": v["path"], "outcome": outcome, "status": state})
            self._save(key, {"done": False, "document_id": doc_id, "steps": steps})
        self._save(key, {"done": True, "document_id": doc_id, "steps": steps})
        self._count("사슬 완료")
        self.versions_done += len(steps)
        if quiet:
            outcomes = "".join("+" if s["outcome"] in ("created", "revised") else "=" if s["outcome"] in ("same", "dup-other") else "!" for s in steps)
            print(f"  사슬 {title}  [{outcomes}] -> 자료 {doc_id}", flush=True)
        self.existing.add((last_name, last_file.stat().st_size))

    def _is_ours(self, doc_id: int, entry: dict, version: dict, file: Path) -> bool:
        """내용이 같다고 온 자료가 이 사슬이 만든 것인지: 제목이 같거나, 원본 이름과 분류 뿌리가 같으면 그렇다고 본다."""
        status, doc = self.server.get(f"/api/documents/{doc_id}")
        if status != 200 or not isinstance(doc, dict):
            return False
        if entry.get("doc_title") and doc.get("title") == entry["doc_title"][:120]:
            return True
        root = " > ".join(p.get("name", "") for p in (doc.get("category_root") or {}).get("path", []))
        return bool(entry.get("category_root")) and root == entry["category_root"] \
            and doc.get("original_name") == (version.get("name") or file.name)

    def _revise(self, doc_id: int, file: Path, fields: dict[str, str], name: str | None = None) -> str:
        for _ in range(600):
            status, body = self.server.upload(f"/api/documents/{doc_id}/revisions", "file", file, fields, name)
            if status == 200:
                return "revised"
            code = error_code(body)
            if code == "document.busy":
                time.sleep(1.0)
                continue
            if code in ("revision.unchanged", "document.duplicate"):
                return "same" if code == "revision.unchanged" else "dup-other"
            return f"error:{code or status}"
        return "error:busy"


def main() -> int:
    parser = argparse.ArgumentParser(description="가져오기 목록대로 파일과 버전 사슬을 올린다")
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--state", type=Path, default=None, help="끝난 항목을 적는 파일(기본: 목록 옆 .state.json)")
    parser.add_argument("--dry-run", action="store_true", help="올리지 않고 무엇을 올릴지만 보여 준다")
    parser.add_argument("--limit", type=int, default=0, help="앞에서 N개 항목만")
    parser.add_argument("--no-analyze", action="store_true", help="AI 정리를 하나도 하지 않는다(나중에 화면에서 다시 정리)")
    args = parser.parse_args()

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    base = Path(manifest["base"])
    items = manifest["items"][: args.limit or None]
    state_path = args.state or args.manifest.with_suffix(".state.json")
    server = Server(args.base_url)
    status, health = server.get("/api/status")
    if status != 200:
        print(f"서버가 응답하지 않습니다({status}). docker compose up -d 로 켰는지 확인하세요.")
        return 1
    print("서버 상태:", json.dumps(health, ensure_ascii=False))

    importer = Importer(server, base, state_path, dry_run=args.dry_run, analyze_last=not args.no_analyze)
    importer.load_existing()
    started = time.time()
    for n, entry in enumerate(items, 1):
        try:
            if "versions" in entry:
                importer.chain(entry)
            else:
                importer.single(entry)
        except (OSError, http.client.HTTPException) as exc:  # 한 항목이 실패해도 나머지는 계속한다
            print(f"  ! 실패({type(exc).__name__}: {exc}) — {entry.get('path') or entry.get('title')}")
            importer._count("실패")
        if n % 25 == 0:
            print(f"-- {n}/{len(items)} 항목, 버전 {importer.versions_done}개, {time.time() - started:.0f}초", flush=True)
    print("\n결과:", json.dumps(importer.counts, ensure_ascii=False))
    print("상태 파일:", os.fspath(state_path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
