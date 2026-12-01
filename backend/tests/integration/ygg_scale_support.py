"""Yggdrasil 규모 시험의 자료 넣기: 올리기 API 를 거치지 않고 SQL·저장소로 바로 넣는다(빠르게).

자료마다 코드 파일(`.py`, 코드 울타리 본문) 하나. 버전 스냅샷은 진짜와 같이 `SnapshotBodies` 로 본문을 객체
저장소(차이 사슬)에 옮겨 넣는다. AI 정리 스냅샷(본문 칸 없음), 가져온 이력 표시, 변경 로그도 섞는다.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone

from psycopg.types.json import Jsonb

from app.adapters.outbound.postgres.snapshot_bodies import SnapshotBodies

T0 = datetime(2026, 8, 1, 9, 0, 0, tzinfo=timezone.utc)
CHAIN_VERSIONS = 39  # 첫 자료는 변경 40개(처음 넣음 + 39)


def _code(doc: int, size_kb: int) -> list[str]:
    lines, i = [], 0
    while sum(len(x) + 1 for x in lines) < size_kb * 1024:
        lines.append(f"def handler_{doc}_{i}(event, context):" if i % 4 == 0 else
                     f"    value_{i} = compute(event['k{i % 7}'], {doc} * {i})  # 단계 {i}")
        i += 1
    return lines


def _fenced(lines: list[str]) -> str:
    return "```python\n" + "\n".join(lines) + "\n```\n"


def _plan(n_docs: int, n_commits: int) -> list[int]:
    """자료마다 버전 수. 합 = n_commits - n_docs."""
    left = n_commits - n_docs
    counts = [0] * n_docs
    counts[0] = min(CHAIN_VERSIONS, left)
    left -= counts[0]
    d = 1
    while left > 0 and d < n_docs:
        take = 10 if left >= 10 else left
        counts[d], left, d = take, left - take, d + 1
    d = n_docs - 1
    while left > 0:  # 자료 수에 비해 변경이 아주 많으면 뒤에서부터 더 얹는다
        counts[d] += 1
        left -= 1
        d = d - 1 if d > 1 else n_docs - 1
    return counts


def _categories(conn) -> list[int]:
    """맨 위 5 × 아래 4 × 그 아래 3. 첫 줄은 `학습 › 생성형 AI와 서비스개발 › 기말 과제`."""
    ids = []
    roots = ["학습", "연구", "회의", "코드", "자료"]
    for r, root in enumerate(roots):
        rid = conn.execute("INSERT INTO categories (name, depth, created_by_kind, color_index) VALUES (%s,1,'user',%s) "
                           "RETURNING id", (root, r)).fetchone()[0]
        ids.append(rid)
        for c in range(4):
            name = "생성형 AI와 서비스개발" if (r, c) == (0, 0) else f"{root}-{c}"
            cid = conn.execute("INSERT INTO categories (parent_id, name, depth, created_by_kind, color_index) "
                               "VALUES (%s,%s,2,'user',%s) RETURNING id", (rid, name, r)).fetchone()[0]
            ids.append(cid)
            for g in range(3):
                gname = "기말 과제" if (r, c, g) == (0, 0, 0) else f"{name}-{g}"
                ids.append(conn.execute("INSERT INTO categories (parent_id, name, depth, created_by_kind, color_index) "
                                        "VALUES (%s,%s,3,'user',%s) RETURNING id", (cid, gname, r)).fetchone()[0])
    return ids


def seed(conn, n_docs: int, n_commits: int, *, big_every: int = 25, size_kb: int = 20, big_kb: int = 100) -> dict:
    """자료 n_docs 개, 변경 n_commits 개를 넣고 커밋한다. 돌려주는 값: {"categories": [...], "docs": [...]}"""
    cats = _categories(conn)
    bodies = SnapshotBodies(conn)
    counts = _plan(n_docs, n_commits)
    doc_ids = []
    for d in range(n_docs):
        lines = _code(d, big_kb if d % big_every == big_every - 1 else size_kb)
        created = T0 + timedelta(minutes=d)
        cat = cats[(d * 7) % len(cats)]
        name = f"mod_{d}.py"
        file_hash = hashlib.sha256(f"file-{d}-0".encode()).hexdigest()
        doc = conn.execute(
            "INSERT INTO documents (kind, original_name, content_hash, mime, size_bytes, title, summary, keywords, "
            "category_id, status, created_at, updated_at) VALUES ('file',%s,%s,'text/x-python',%s,%s,%s,%s,%s,'done',%s,%s) "
            "RETURNING id", (name, file_hash, len(lines) * 40, f"모듈 {d}", f"요약 {d}", ["코드", f"k{d % 9}"], cat,
                             created, created)).fetchone()[0]
        doc_ids.append(doc)
        conn.execute("INSERT INTO audit_log (at, actor_kind, actor_login_id, action, target_type, target_id) "
                     "VALUES (%s,'user','owner','document.created','document',%s)", (created, doc))
        imported = d % 5 == 0
        if imported:
            conn.execute("INSERT INTO change_marks (document_id, version_no, authored_at, note) VALUES (%s,0,%s,%s)",
                         (doc, created - timedelta(days=200 - d % 100), f"orig/{name}"))
        state = {"title": f"모듈 {d}", "summary": f"요약 {d}", "keywords": ["코드", f"k{d % 9}"], "category_id": cat,
                 "original": {"content_hash": file_hash, "original_name": name, "mime": "text/x-python",
                              "size_bytes": len(lines) * 40}}
        at = created
        for v in range(1, counts[d] + 1):
            at = at + timedelta(seconds=30 + v)
            ai = v % 4 == 2  # AI 정리: 본문·원본 칸이 없는 스냅샷
            snap = {"title": state["title"], "summary": state["summary"], "keywords": state["keywords"],
                    "category_id": state["category_id"], "category_reason": None,
                    "locks": {"title": False, "summary": False, "category": False}}
            if not ai:
                snap["body_markdown"] = _fenced(lines)
                snap["original"] = state["original"]
            stored = bodies.externalize(doc, snap)
            conn.execute("INSERT INTO document_versions (document_id, version_no, snapshot, changed_by_kind, created_at) "
                         "VALUES (%s,%s,%s,%s,%s)", (doc, v, Jsonb(stored), "ai" if ai else "user", at))
            action = "document.analyzed" if ai else "document.revision_uploaded"
            conn.execute("INSERT INTO audit_log (at, actor_kind, actor_login_id, action, target_type, target_id) "
                         "VALUES (%s,%s,%s,%s,'document',%s)", (at, "ai" if ai else "user", None if ai else "owner",
                                                               action, doc))
            if ai:
                state = {**state, "summary": f"AI 요약 {d}-{v}"}
            else:
                lines = list(lines)
                for j in range(3):
                    lines[(v * 37 + j * 11) % len(lines)] = f"    patched_{v}_{j} = fix({d}, {v})  # 고침"
                lines.append(f"# version {v}")
                new_hash = hashlib.sha256(f"file-{d}-{v}".encode()).hexdigest()
                state = {**state, "original": {**state["original"], "content_hash": new_hash}}
                if imported:
                    conn.execute("INSERT INTO change_marks (document_id, version_no, authored_at, note) "
                                 "VALUES (%s,%s,%s,%s)", (doc, v, at - timedelta(days=150), json.dumps(v)))
        conn.execute("UPDATE documents SET summary = %s, content_hash = %s, updated_at = %s WHERE id = %s",
                     (state["summary"], state["original"]["content_hash"], at, doc))
        conn.execute("INSERT INTO document_texts (document_id, markdown, converter) VALUES (%s,%s,'code')",
                     (doc, _fenced(lines)))
        if d % 50 == 49:
            conn.commit()
    conn.commit()
    return {"categories": cats, "docs": doc_ids}
