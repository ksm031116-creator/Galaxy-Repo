"""되돌리기는 그 변경 직후의 전체 모습(본문·원본 파일·분류 이유 포함)으로 돌아간다 (메모리 가짜 저장소)."""
from app.domain.versions import snapshot_of
from tests.unit.application.test_revisions_yggdrasil import Uow, env, revise  # noqa: F401
from tests.unit.fakes import ACTOR

V1_BODY = "```python\nprint(1)\n```\n"
V2_BODY = "```python\nprint(2)\n```\n"


def ai_analyze(env, title):
    """AI 정리: 본문을 모르는 스냅샷(본문·원본 칸 없음)을 남기고 제목·요약·분류 이유를 바꾼다."""
    store, blobs, docs, revisions, versions, q, i, advance = env
    advance()
    doc = {k: v for k, v in Uow(store).documents.get(i).items() if k != "markdown"}
    Uow(store).document_versions.add_snapshot(i, snapshot_of(doc), "ai", None)
    store.docs[i].update(title=title, summary=f"{title} 요약", category_reason=f"{title} 이유", status="done")
    store.audit.append(dict(action="document.analyzed", target_id=i, actor_kind="ai", actor_login_id=None,
                            detail={}, at=store.clock))


def v2_flow(env):
    """V1 올림 -> AI 정리 -> 새 버전(V2) -> AI 정리."""
    store, blobs, docs, revisions, versions, q, i, advance = env
    store.docs[i]["category_reason"] = None
    ai_analyze(env, "AI1")
    revise(env, b"print(2)\n", "a2.py")
    store.texts[i]["markdown"] = V2_BODY  # 변환 결과(V2)
    store.docs[i]["status"] = "done"
    ai_analyze(env, "AI2")


def test_restore_first_change_brings_back_body_original_and_reason(env):
    store, blobs, docs, revisions, versions, q, i, advance = env
    v1_hash = store.docs[i]["content_hash"]
    v2_flow(env)
    log = list(reversed(q.log(document_id=i)["items"]))
    assert [c["action"] for c in log] == ["created", "analyzed", "revision_uploaded", "analyzed"]
    advance()
    out = versions.restore(ACTOR, i, log[0]["restore_version_no"])
    assert out["title"] == "코드" and out["body_markdown"] == V1_BODY
    doc = store.docs[i]
    assert doc["content_hash"] == v1_hash and doc["original_name"] == "a.py" and doc["status"] == "done"
    assert doc["category_reason"] is None
    detail = store.audit[-1]["detail"]
    assert "body_markdown" in detail["fields"] and "original" in detail["fields"]
    assert store.versions[-1]["snapshot"]["original"]["original_name"] == "a2.py"
    head = q.log(document_id=i)["items"][0]
    assert head["action"] == "restored" and {"body_markdown", "original"} <= set(head["fields"])
    path, name = revisions.original(i, head["id"])
    assert path == f"/blob/{v1_hash}" and name == "a.py"
    old = [c for c in q.log(document_id=i)["items"] if c["action"] == "revision_uploaded"][0]
    assert revisions.original(i, old["id"])[1] == "a2.py"  # 옛 변경의 원본은 그 시점 파일 그대로


def test_restore_the_revision_commit_brings_back_v2(env):
    store, blobs, docs, revisions, versions, q, i, advance = env
    v2_flow(env)
    v2_hash = store.docs[i]["content_hash"]
    log = list(reversed(q.log(document_id=i)["items"]))
    advance()
    versions.restore(ACTOR, i, log[0]["restore_version_no"])
    assert store.docs[i]["content_hash"] != v2_hash
    advance()
    out = versions.restore(ACTOR, i, log[2]["restore_version_no"])  # revision_uploaded 변경 직후
    assert out["body_markdown"] == V2_BODY
    assert store.docs[i]["content_hash"] == v2_hash and store.docs[i]["original_name"] == "a2.py"


def test_restore_with_only_the_original_different_is_not_skipped(env):
    store, blobs, docs, revisions, versions, q, i, advance = env
    first = store.docs[i]["content_hash"]
    revise(env, b"print(1) \n", "same-text.py")
    store.docs[i]["status"] = "done"  # 글은 그대로, 파일만 다르다
    versions.restore(ACTOR, i, 1)
    assert store.docs[i]["content_hash"] == first
    assert store.audit[-1]["detail"]["fields"] == ["original"]
    assert not any(j["kind"] == "reindex" for j in store.jobs)
