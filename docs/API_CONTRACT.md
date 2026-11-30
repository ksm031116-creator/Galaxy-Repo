# 서버와 화면의 약속 (API)

서버(`backend/`)와 화면(`frontend/`)을 동시에 만들기 위해, 주고받는 모양을 먼저 정한다.
**양쪽 모두 이 문서를 따른다.** 바꿔야 하면 이 문서를 먼저 고친다. 설계서 §3.4의 요약을 구체화한 것이다.

## 공통 규칙

- 주소는 모두 `/api`로 시작한다. 주고받는 형식은 JSON(파일 올리기만 `multipart/form-data`).
- 상태를 바꾸는 요청(POST, PATCH, DELETE)에는 헤더 `X-Requested-With: galaxy-archive`가 있어야 한다.
- 시각은 ISO 8601 UTC 문자열(예: `2026-11-30T12:34:56Z`). 번호(`id`)는 정수.
- 오류는 문장이 아니라 코드로 준다. 화면이 코드를 문장으로 바꾼다.

```json
{ "error": { "code": "document.duplicate", "detail": { "document_id": 12 } } }
```

| HTTP | 뜻 |
|---|---|
| 400 | 입력이 잘못됨 (`*.invalid`, `upload.empty`) |
| 401 / 403 | 로그인 필요 / 권한 없음 (`auth.required`, `auth.forbidden`, `request.bad_host`, `request.bad_origin`) |
| 404 | 없음 (`document.not_found`, `job.not_found`, `category.not_found`) |
| 409 | 충돌 (`document.duplicate`, `document.in_trash`, `document.conflict`) |
| 413 | 너무 큼 (`upload.too_large`) |
| 503 | 잠시 쓸 수 없음 (`ai.unavailable`) |

## 공통 모양

**DocumentSummary**

```json
{
  "id": 12,
  "kind": "file",
  "title": "브랜드 리뉴얼 사례 모음",
  "original_name": "brand_cases.pdf",
  "mime": "application/pdf",
  "size_bytes": 482133,
  "status": "done",
  "status_detail": null,
  "summary": "세 줄 이내 요약",
  "keywords": ["브랜드", "리뉴얼"],
  "partial_summary": false,
  "category": { "id": 3, "name": "브랜드", "color_index": 2, "path": [ { "id": 1, "name": "마케팅" }, { "id": 3, "name": "브랜드" } ] },
  "uploaded_by": { "id": 1, "login_id": "owner" },
  "created_at": "2026-11-30T12:00:00Z",
  "updated_at": "2026-11-30T12:03:00Z",
  "deleted_at": null
}
```

- `kind`: `file` | `url` | `memo` | `paper`
- `status`: `queued` | `converting` | `indexing` | `analyzing` | `waiting_ai` | `done` | `convert_failed` | `ai_failed`
- `status_detail`: 실패나 대기의 이유 코드(예: `convert.unsupported`, `convert.timeout`, `ai.no_token`, `ai.quota`). 없으면 `null`
- `title`은 AI 정리 전에는 파일 이름(확장자 제외)이다. `summary`는 정리 전 `null`, `keywords`는 빈 목록, `category`는 "미분류"다.

**DocumentDetail** = DocumentSummary에 다음을 더한 것

```json
{
  "body_markdown": "# 변환된 글 ...",
  "source_url": null,
  "category_reason": "브랜드 리뉴얼 사례를 다뤄 브랜드로 분류",
  "category_by": "ai",
  "locks": { "title": false, "summary": false, "category": false },
  "row_version": 4,
  "has_original": true,
  "converter": "pymupdf",
  "quality_note": null
}
```

## 자료

| 요청 | 설명 | 응답 |
|---|---|---|
| `POST /api/documents/files` | 파일 여러 개 올리기. 폼 필드 이름은 `files` | 200 `{ "items": [UploadResult] }` (파일마다 결과가 따로 온다) |
| `POST /api/documents/url` | 기사 주소 넣기. `{ "url": "https://..." }` | 201 `{ "document": DocumentSummary }` / 400 `url.invalid`, `url.blocked` |
| `POST /api/documents/memo` | 메모 넣기. `{ "title": "선택", "text": "내용" }` | 201 `{ "document": DocumentSummary }` / 400 `memo.empty` |
| `GET /api/documents` | 목록(최근 것부터). 쿼리 `category_id`, `status`, `kind`, `limit`(기본 50, 최대 200), `cursor` | 200 `{ "items": [DocumentSummary], "next_cursor": "..." 또는 null, "total": 132 }` |
| `GET /api/documents/{id}` | 보기 | 200 DocumentDetail |
| `PATCH /api/documents/{id}` | 고치기. 아래 참고 | 200 DocumentDetail / 409 `document.conflict` |
| `DELETE /api/documents/{id}` | 휴지통으로 | 204 |
| `POST /api/documents/{id}/reanalyze` | 다시 정리(AI) | 202 `{ "job_id": 88 }` |
| `POST /api/documents/{id}/retry` | 변환 다시 시도 | 202 `{ "job_id": 89 }` |
| `GET /api/documents/{id}/original` | 원본 내려받기(첨부로 내려간다) | 파일 |

**UploadResult**

```json
{ "file_name": "a.pdf", "result": "created", "document": { }, "error_code": null }
```

- `result`: `created` | `duplicate` | `in_trash` | `rejected`
- `duplicate`와 `in_trash`는 `document`에 이미 있는 자료를 담는다. `rejected`는 `error_code`에 `upload.too_large` | `upload.empty`를 담고 `document`는 `null`이다.
- 지원하지 않는 형식도 `created`로 받는다(원본만 보관, 나중에 상태가 `convert_failed` + `convert.unsupported`).

**PATCH 본문** (바꿀 것만 보낸다. `row_version`은 필수)

```json
{
  "row_version": 4,
  "title": "새 제목",
  "summary": "새 요약",
  "keywords": ["a", "b"],
  "category_id": 5,
  "body_markdown": "고친 본문",
  "locks": { "title": true, "summary": true, "category": true }
}
```

- 사람이 `title`, `summary`, `category_id`를 고치면 서버가 그 항목의 잠금("직접 수정함")을 자동으로 켠다. `locks`에 `false`를 보내면 잠금을 풀어 다시 AI에 맡긴다.
- `row_version`이 서버 값과 다르면 409 `document.conflict`이고 `detail.current`에 최신 DocumentDetail을 담는다.

## 검색과 AI 답변

| 요청 | 설명 | 응답 |
|---|---|---|
| `GET /api/search?q=...` | 문장 검색. 쿼리 `limit`(기본 20), `category_id`, `kind` | 200 SearchResponse |
| `POST /api/answers` | AI 답변 요청. `{ "question": "..." }` | 202 `{ "job_id": 90 }` / 503 `ai.unavailable` |
| `GET /api/jobs/{id}` | 작업 상태 보기(답변, 다시 정리 등) | 200 Job |

**SearchResponse**

```json
{
  "query": "지난번 저장한 브랜드 사례",
  "semantic_available": true,
  "results": [
    { "document": { }, "score": 0.83, "excerpt": "일치한 부분 발췌", "excerpt_from": "body", "heading_path": "2장 > 사례" }
  ]
}
```

- `excerpt_from`: `body`(본문 조각) | `meta`(제목·요약에서 일치. 이때 `excerpt`는 요약이다)
- 뜻 검색용 모델을 못 쓰면 `semantic_available`이 `false`이고 키워드 결과만 온다.

**Job**

```json
{ "id": 90, "kind": "answer", "status": "done", "error_code": null, "result": { } }
```

- `status`: `queued` | `running` | `done` | `failed` | `waiting_quota`
- `kind`가 `answer`이고 `done`이면 `result`는 다음과 같다.

```json
{
  "found": true,
  "answer": "문장으로 된 답",
  "citations": [ { "document_id": 12, "title": "브랜드 리뉴얼 사례 모음", "quote": "원문에 실제로 있는 문장", "heading_path": "2장 > 사례" } ]
}
```

- 근거를 못 찾으면 `found`가 `false`, `answer`는 빈 문자열, `citations`는 빈 목록이다. 화면이 "찾지 못했다"를 보여 준다.

## 카테고리

| 요청 | 설명 | 응답 |
|---|---|---|
| `GET /api/categories` | 카테고리 전체(납작한 목록. 화면이 나무로 만든다) | 200 `{ "items": [Category] }` |

**Category**

```json
{ "id": 3, "parent_id": 1, "name": "브랜드", "description": "브랜드 전략과 사례", "depth": 2, "color_index": 2, "document_count": 14, "is_new": false, "is_uncategorized": false }
```

- `document_count`는 그 카테고리에 바로 들어 있는 자료 수(아래 카테고리 것은 뺀다. 휴지통 제외).
- 카테고리별 자료는 `GET /api/documents?category_id=3`으로 받는다.

## 전체 구조 화면

| 요청 | 설명 | 응답 |
|---|---|---|
| `GET /api/galaxy` | 별과 카테고리 위치를 한꺼번에 | 200 Galaxy |
| `POST /api/galaxy/relayout` | 다시 배치 | 202 `{ "job_id": 91 }` |

**Galaxy**

```json
{
  "layout_version": 1,
  "categories": [ { "id": 3, "parent_id": 1, "name": "브랜드", "color_index": 2, "center": [12.5, 0.0, -40.1], "document_count": 14 } ],
  "stars": [ { "document_id": 12, "title": "브랜드 리뉴얼 사례 모음", "category_id": 3, "position": [14.1, 2.3, -38.0], "pending": false, "status": "done", "created_at": "2026-11-30T12:00:00Z" } ]
}
```

- `pending`이 `true`인 별은 아직 분류 전이라 "처리 중" 자리에 임시로 놓인 것이다.

## 상태

| 요청 | 설명 | 응답 |
|---|---|---|
| `GET /api/health` | 서버가 켜져 있는지 | 200 `{ "status": "ok", "database": "up" }` |
| `GET /api/status` | 화면 위쪽 안내에 쓸 전체 상태 | 200 아래 모양 |

```json
{
  "ai": { "available": false, "reason": "ai.no_token" },
  "queue": { "ingest": 2, "ai": 5 },
  "documents": { "total": 132, "processing": 7, "failed": 1 }
}
```

- `ai.reason`: `null` | `ai.no_token` | `ai.quota` | `ai.login_failed` | `ai.member_disabled`

## 계정 (순서 2)

| 요청 | 설명 | 응답 |
|---|---|---|
| `GET /api/session` | 지금 상태 | 200 `{ "mode": "single_owner" 또는 "accounts", "setup_required": false, "user": { "id": 1, "login_id": "owner", "role": "owner" } 또는 null }` |
| `POST /api/setup` | 최초 설정. `{ "setup_code": "...", "password": "..." }` | 204 / 400 `setup.bad_code`, `password.too_short` |
| `POST /api/auth/register` | 가입 요청. `{ "login_id": "...", "password": "..." }` | 202 / 409 `auth.id_taken` / 429 `auth.too_many_requests` |
| `POST /api/auth/login` | 로그인. `{ "login_id": "...", "password": "..." }` | 204 / 401 `auth.bad_credentials`, `auth.pending`, `auth.rejected`, `auth.locked` |
| `POST /api/auth/logout` | 로그아웃 | 204 |
| `GET /api/admin/accounts` | 계정과 가입 요청 목록(소유자) | 200 `{ "items": [ { "id": 2, "login_id": "kim", "role": "member", "status": "pending", "created_at": "..." } ] }` |
| `POST /api/admin/accounts/{id}/approve` · `/reject` | 승인·거절(소유자) | 204 |

- `mode`가 `single_owner`이면 로그인 화면 없이 바로 쓴다(순서 1).

## 변경 로그와 휴지통 (순서 2)

| 요청 | 설명 | 응답 |
|---|---|---|
| `GET /api/audit` | 변경 로그(최근 것부터). 쿼리 `actor`, `action`, `document_id`, `limit`, `cursor` | 200 `{ "items": [AuditEntry], "next_cursor": null }` |
| `GET /api/trash` | 휴지통 목록 | 200 `{ "items": [DocumentSummary에 "purge_at"을 더한 것] }` |
| `POST /api/trash/{id}/restore` | 복구 | 200 DocumentDetail |
| `DELETE /api/trash/{id}` | 완전히 지우기(소유자) | 204 |

**AuditEntry**

```json
{
  "id": 501,
  "at": "2026-11-30T12:03:00Z",
  "actor": { "kind": "ai", "login_id": "owner", "on_behalf_of": "owner" },
  "action": "document.analyzed",
  "target": { "type": "document", "id": 12, "title": "브랜드 리뉴얼 사례 모음" },
  "detail": { }
}
```

- `actor.kind`: `user` | `ai` | `system`
- `action` 예: `document.created`, `document.updated`, `document.deleted`, `document.restored`, `document.purged`, `document.analyzed`, `category.created`, `category.merged`, `category.renamed`, `account.requested`, `account.approved`, `account.rejected`, `settings.changed`

## 작업 종류 (서버 안쪽 약속)

| 종류 | 줄 | 누가 넣는가 | 하는 일 |
|---|---|---|---|
| `convert` | ingest | 파일·메모를 올릴 때 | 변환 → 조각내기 → 색인 → `analyze` 넣기 |
| `fetch` | ingest | 기사 주소를 넣을 때 | 본문 가져오기 → 조각내기 → 색인 → `analyze` 넣기 |
| `reindex` | ingest | 편집 뒤, AI 정리 뒤 | 조각과 검색용 값을 지우고 다시 넣는다. `payload.scope`는 `all` 또는 `meta` |
| `purge` | ingest | 예약 고리(하루 한 번) | 30일 지난 휴지통 비우기 |
| `analyze` | ai | 색인이 끝났을 때, 다시 정리를 누를 때 | 요약·분류, 별 자리 정하기, `reindex`(meta) 넣기 |
| `answer` | ai (맨 앞) | AI 답변을 요청할 때 | 검색 → Claude → 근거 확인 → `result` 저장 |
| `category_review` | ai | 예약 고리(정리 10건마다) | 카테고리 합치기·이름 고치기 |
