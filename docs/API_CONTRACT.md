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
| 409 | 충돌 (`document.duplicate`, `document.in_trash`, `document.conflict`, `category.not_empty`, `category.protected`) |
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
  "quality_note": null,
  "category_root": null
}
```

- `category_root`: 소유자가 정한 분류 뿌리 `{ "id": 7, "name": "텍스트 처리", "path": [ { "id": 6, "name": "학습" }, { "id": 7, "name": "텍스트 처리" } ] }`. 정하지 않았거나 그 카테고리가 지워졌으면(합쳐졌어도) `null`이다. 목록(DocumentSummary)에는 없다.

## 자료

| 요청 | 설명 | 응답 |
|---|---|---|
| `POST /api/documents/files` | 파일 여러 개 올리기. 폼 필드 이름은 `files`. 선택 폼 항목 `authored_at`, `note`, `analyze`(아래 "가져온 이력"), `category_root`, `title`(아래 "분류 뿌리와 제목"). 모두 소유자만 | 200 `{ "items": [UploadResult] }` (파일마다 결과가 따로 온다) / 400 `request.invalid` / 403 `auth.forbidden` |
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
- 받는 형식: PDF, HWP(HWPX 포함), Word(.docx), 발표 자료(.pptx), 엑셀(.xlsx), Markdown, 텍스트, 코드·설정 파일, 실행 기록(.log). 파일 하나는 200MB까지(넘으면 413 `upload.too_large`, 파일마다 `rejected`).
- `.pptx`·`.xlsx`는 글이 든 XML만 읽어 Markdown으로 바꾼다(슬라이드마다 `## 슬라이드 N: 제목`, 시트마다 `## 시트 이름`과 표, 시트당 200행×30열까지). 암호 건 파일은 `convert.encrypted`, 깨진 파일은 `convert.corrupt`.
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
  "locks": { "title": true, "summary": true, "category": true },
  "category_root": "학습 > 텍스트 처리"
}
```

- 사람이 `title`, `summary`, `category_id`를 고치면 서버가 그 항목의 잠금("직접 수정함")을 자동으로 켠다. `locks`에 `false`를 보내면 잠금을 풀어 다시 AI에 맡긴다.
- `row_version`이 서버 값과 다르면 409 `document.conflict`이고 `detail.current`에 최신 DocumentDetail을 담는다.
- `category_root`: 분류 뿌리(아래 "분류 뿌리와 제목")를 바꾼다. 같은 형식의 글이거나 `null`(뿌리를 없앤다). **소유자만**(팀원은 403 `auth.forbidden`), 형식 오류는 400 `request.invalid`. 뿌리를 바꾸는 것만으로는 버전이 생기지 않는다. 뿌리를 정했는데 자료의 지금 카테고리가 뿌리 밖이면(사람이 잠가 둔 자료는 제외) 뿌리로 옮기고, 이 이동은 다른 카테고리 변경처럼 이전 상태를 버전으로 남기지만 카테고리를 잠그지는 않는다. 그 뒤 `POST /api/documents/{id}/reanalyze`를 하면 뿌리 안에서 다시 분류된다.

## 검색과 AI 답변

| 요청 | 설명 | 응답 |
|---|---|---|
| `GET /api/search?q=...` | 문장 검색. 쿼리 `limit`(기본 20, 최대 50 — 넘으면 50으로 자른다), `category_id`, `kind` | 200 SearchResponse |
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
| `DELETE /api/categories/{id}` | 카테고리 지우기(소유자). 그 카테고리와 **아래 카테고리 전부**를 함께 지운다 | 204 |

**Category**

```json
{ "id": 3, "parent_id": 1, "name": "브랜드", "description": "브랜드 전략과 사례", "depth": 2, "color_index": 2, "document_count": 14, "is_new": false, "is_uncategorized": false }
```

- `document_count`는 그 카테고리에 바로 들어 있는 자료 수(아래 카테고리 것은 뺀다. 휴지통 제외).
- 카테고리별 자료는 `GET /api/documents?category_id=3`으로 받는다.

**카테고리 지우기 (FR18의 지우기)**
- 소유자만 한다(팀원은 403 `auth.forbidden`). 지운 카테고리와 아래 카테고리는 `GET /api/categories`, `GET /api/galaxy`, 변경 기록 나무에 더는 나오지 않는다.
- 그 카테고리와 아래 카테고리에 **살아 있는 자료(휴지통에 없는 자료)가 하나라도 있으면** 지우지 않고 409 `category.not_empty`, `detail`은 `{ "document_count": 3 }`. 휴지통에 있는 자료가 가리키고 있는 것은 괜찮다.
- 휴지통의 자료를 되살릴 때는 기존 규칙(`restore_detail`)대로 가장 가까운 살아 있는 위 카테고리, 없으면 "미분류"로 간다.
- "미분류"는 지울 수 없다: 409 `category.protected`. 없는 번호·이미 지운 카테고리는 404 `category.not_found`.
- 변경 로그에 `category.deleted`를 남긴다. `target`은 `{ "type": "category", "id", "title": 이름 }`, `detail`은 `{ "path": ["마케팅", "브랜딩 사례"], "descendant_count": 1 }`(함께 지운 아래 카테고리 수).

## 전체 구조 화면

| 요청 | 설명 | 응답 |
|---|---|---|
| `GET /api/galaxy` | 별과 카테고리 위치를 한꺼번에 | 200 Galaxy |
| `POST /api/galaxy/relayout` | 다시 배치 | 202 `{ "job_id": 91 }` |

**Galaxy**

```json
{
  "layout_version": 1,
  "categories": [ { "id": 3, "parent_id": 1, "name": "브랜드", "color_index": 2, "center": [12.5, 0.0, -40.1], "document_count": 14, "total_document_count": 31, "radius": 58.2 } ],
  "stars": [ { "document_id": 12, "title": "브랜드 리뉴얼 사례 모음", "category_id": 3, "position": [14.1, 2.3, -38.0], "pending": false, "status": "done", "created_at": "2026-11-30T12:00:00Z", "born_at": "2025-09-10T07:09:59Z" } ]
}
```

- `born_at`은 별이 태어난 때다(타임랩스, FR119). Git 이력 등에서 가져온 자료는 원래 처음 기록된 시각, 직접 올린 자료는 `created_at`과 같다.
- `pending`이 `true`인 별은 아직 분류 전이라 "처리 중" 자리에 임시로 놓인 것이다.
- `document_count`는 그 카테고리에 **바로** 든 자료 수, `total_document_count`는 아래 카테고리까지 합친 자료 수다(휴지통 제외, FR118).
- `radius`는 그 카테고리 묶음(자기 별과 아래 카테고리 전부)을 감싸는 공의 반지름이다. 저장된 별 자리와 아래 카테고리 중심에서 계산하므로 화면은 `center`와 `radius`로 카메라를 맞춘다. 별이 없어도 0보다 크다.
- 카테고리 중심은 나무 구조대로 놓인다(설계 §9.1-10): 아래 카테고리는 부모 묶음 안에, 형제 묶음끼리는 겹치지 않는다. 이것은 `POST /api/galaxy/relayout` 뒤에 보장되고, 그 사이에 새로 생긴 카테고리는 부모 둘레의 다음 자리에 놓인다.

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
- `action` 예: `document.created`, `document.updated`, `document.deleted`, `document.restored`, `document.purged`, `document.analyzed`, `category.created`, `category.merged`, `category.renamed`, `category.deleted`, `account.requested`, `account.approved`, `account.rejected`, `settings.changed`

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

## 계정에 대한 보충 (순서 2)

- 계정 `role`은 `owner` | `member`, `status`는 `setup_pending` | `pending` | `approved` | `rejected` | `suspended` | `deleted` 가운데 하나다(설계서 §4.1). 화면은 `approved`를 "사용 중", `suspended`를 "정지됨"으로 보여 준다.
- 최초 설정(`POST /api/setup`)이 끝나면 서버가 바로 로그인시킨다(세션 쿠키를 준다). 소유자 ID는 `GET /api/session`의 `setup_owner_login_id`로 알려 준다(설정이 필요할 때만 있다).
- `GET /api/audit`의 `actor`는 행위자 종류(`user` | `ai` | `system`)다. 로그인 ID로 거르려면 `login_id` 쿼리를 쓴다.
- `GET /api/documents?category_id=`는 그 카테고리에 바로 든 자료만 준다. `include_descendants=true`를 주면 아래 카테고리의 자료도 함께 준다.
- 휴지통의 자료는 `GET /api/documents/{id}`로 열리지 않는다(404). 휴지통 목록의 내용만 본다.
- 로그인이 필요한데 없으면 모든 `/api` 요청이 401 `auth.required`를 준다(`/api/health`, `/api/session`, `/api/setup`, `/api/auth/*` 제외).

## 순서 3의 약속

### 버전과 AI 작업 되돌리기 (FR71, FR72)

| 요청 | 설명 | 응답 |
|---|---|---|
| `GET /api/documents/{id}/versions` | 이전 버전 목록(최근 것부터) | 200 `{ "items": [Version] }` |
| `GET /api/documents/{id}/versions/{version_no}` | 그 버전의 내용 | 200 `{ "version": Version, "snapshot": { "title": "...", "summary": "...", "keywords": [], "category": { }, "body_markdown": "..." } }` |
| `POST /api/documents/{id}/versions/{version_no}/restore` | 그 버전으로 되돌리기(새 버전으로 기록된다) | 200 DocumentDetail |
| `GET /api/change-sets` | AI가 한 번에 한 변경 묶음(최근 것부터). 쿼리 `limit`, `cursor` | 200 `{ "items": [ChangeSet], "next_cursor": null }` |
| `POST /api/change-sets/{id}/revert` | 묶음을 통째로 되돌리기 | 204 / 409 `change_set.already_reverted` |

```json
{ "version_no": 3, "at": "2026-11-30T12:03:00Z", "changed_by": { "kind": "ai", "login_id": "owner" }, "fields": ["title", "summary", "category"], "change_set_id": 41 }
```

```json
{ "id": 41, "kind": "analyze", "at": "2026-11-30T12:03:00Z", "actor": { "kind": "ai", "login_id": "owner", "on_behalf_of": "owner" }, "summary": "document.analyzed", "item_count": 4, "reverted_at": null }
```

- `ChangeSet.kind`: `analyze`(다시 정리도 여기) | `category_review` | `revert`. `summary`는 문장이 아니라 코드(`document.analyzed`, `category.reviewed`, `change_set.reverted`)이고 화면이 문장으로 바꾼다.

### 토큰 한도와 사용량 (AI03~AI07)

| 요청 | 설명 | 응답 |
|---|---|---|
| `GET /api/usage` | 내 사용량. 소유자에게는 팀 전체와 사람별 값도 준다 | 200 아래 모양 |
| `GET /api/admin/settings` | 한도 설정 보기(소유자) | 200 Settings |
| `PATCH /api/admin/settings` | 한도 설정 바꾸기(소유자). 바꿀 것만 보낸다 | 200 Settings |

```json
{
  "me": { "used_today": 42000, "limit_per_day": 150000, "remaining": 108000, "unlimited": false },
  "team": { "used_today": 90000, "limit_per_day": 400000 },
  "by_account": [ { "account": { "id": 2, "login_id": "kim", "role": "member" }, "used_today": 42000, "used_week": 180000 } ]
}
```

```json
{ "member_ai_enabled": true, "member_daily_tokens": 150000, "team_daily_tokens": 400000, "per_request_tokens": 40000 }
```

- 소유자는 `me.unlimited`가 `true`이고 `limit_per_day`와 `remaining`은 `null`이다. 팀원에게는 `team`과 `by_account`가 `null`이다.
- 한도를 넘은 팀원이 AI 답변을 요청하면 429 `ai.quota_exceeded`, 팀원 AI가 꺼져 있으면 403 `ai.member_disabled`를 준다. 올린 자료는 받고 상태가 `waiting_ai` + `status_detail` `ai.quota` 또는 `ai.member_disabled`가 된다.

### 논문 URL → PDF (FR80~FR82)

| 요청 | 설명 | 응답 |
|---|---|---|
| `POST /api/papers` | 논문 주소 넣기. `{ "url": "https://arxiv.org/abs/2401.00001" }` | 201 `{ "document": DocumentSummary }` (`kind`는 `paper`) / 400 `url.invalid`, `url.blocked` |

- 서버가 뒤에서 무료 공개본 PDF를 찾아 내려받고(작업 종류 `paper_fetch`, 변환 줄), 그 뒤는 일반 파일과 같이 처리한다.
- 무료 공개본이 없으면 PDF 없이 정보만 저장한다. 이때 `status_detail`은 `paper.no_open_access`이고 `has_original`은 `false`다. 화면은 "PDF를 직접 올려 주세요" 안내를 보여 준다.
- 논문 정보를 못 찾으면 `status`가 `convert_failed`, `status_detail`이 `paper.not_found`다.
- DocumentDetail에 `paper`가 더해진다(논문이 아니면 `null`).

```json
{ "title": "논문 제목", "authors": ["Kim", "Lee"], "year": 2024, "venue": "arXiv", "doi": "10.48550/arXiv.2401.00001", "arxiv_id": "2401.00001", "landing_url": "https://arxiv.org/abs/2401.00001", "pdf_url": "https://arxiv.org/pdf/2401.00001", "open_access": true, "license": null }
```

### 관련 자료 (FR33)

| 요청 | 설명 | 응답 |
|---|---|---|
| `GET /api/documents/{id}/related` | 내용이 비슷한 자료. 쿼리 `limit`(기본 5) | 200 `{ "items": [ { "document": DocumentSummary, "score": 0.71 } ] }` |

- A의 관련 자료에 B가 있으면 B의 관련 자료에도 A가 있다(서로 가장 가까운 것끼리가 아니라, 기준 점수 이상인 쌍을 양쪽에 모두 보여 준다).

### 백업 (FR73)

| 요청 | 설명 | 응답 |
|---|---|---|
| `GET /api/admin/backups` | 백업 목록(소유자) | 200 `{ "items": [ { "name": "backup-20261201-0130.tar.gz", "size_bytes": 1234567, "created_at": "..." } ] }` |
| `POST /api/admin/backups` | 지금 백업 만들기(소유자) | 202 `{ "job_id": 95 }` |

- 복원은 화면에서 하지 않는다. README에 적은 명령으로 한다(백업 뒤에 생긴 자료가 사라지므로 실수로 누르지 않게).

## 작업 종류 보충

| 종류 | 줄 | 누가 넣는가 | 하는 일 |
|---|---|---|---|
| `relayout` | ingest | 다시 배치를 누를 때 | 모든 별과 카테고리 자리를 새로 계산 |
| `paper_fetch` | ingest | 논문 주소를 넣을 때 | 논문 정보 찾기 → 무료 공개본 PDF 내려받기 → `convert` 넣기 |
| `backup` | ingest | 백업을 누를 때 | 데이터베이스와 원본 파일을 묶어 저장 |

## 화면과 서버를 맞춰 보며 확정한 것 (fix/contract-alignment)

서버가 실제로 주는 응답을 `frontend/tests/fixtures/server/*.json`으로 기록해 화면 형식과 견줬다(`scripts/test.sh record-fixtures`, README "개발" 절).
두 쪽이 이미 같게 하고 있는데 위 문서에 없던 것을 여기에 적는다.

### 버전
- **`version_no` N은 N번째 변경이 일어나기 "전"의 모습이다.** 지금 모습은 목록에 없다. 첫 변경 전에는 버전이 없다.
  목록 맨 위(가장 큰 번호)가 "바로 전 모습"이고, 어느 버전으로든 되돌릴 수 있다(되돌리기도 새 변경이라 그 전 모습이 새 버전이 된다).
- `Version.fields`는 **그 버전의 모습과 그다음 모습(다음 버전 또는 지금)이 다른 항목**이다. 이름은 `title`, `summary`, `keywords`, `category`, `body_markdown`이다(`body`가 아니다).
- `snapshot`은 `title`, `summary`, `keywords`, `category`(CategoryRef 또는 null)에 더해 `category_id`, `category_reason`, `locks`가 오고,
  **`body_markdown`은 AI 정리가 남긴 버전에는 없다**(본문을 모르는 쪽이 만든 스냅샷). 화면은 없는 본문을 "달라짐"으로 보이지 않는다.
- **이 버전으로 되돌리기 = 그 변경 직후의 전체 모습**(제목·요약·핵심 단어·카테고리·잠금 + 본문 + 원본 파일). 버전의 스냅샷에 본문·원본 칸이 없으면(AI 정리가 남긴 것)
  그보다 뒤 스냅샷 가운데 가장 가까운 것의 값을 그 시점의 값으로 본다(Yggdrasil 변경 목록과 같은 규칙). 뒤 스냅샷 어디에도 없으면 지금 값 그대로다.
  원본 파일이 달라지면 원본 정보(지문·이름·mime·크기)도 되돌리고, 되돌리기 변경의 `fields`에 `original`이 들어간다(본문만 같고 원본만 달라도 건너뛰지 않는다).
  옛 원본 파일은 자료가 살아 있는 동안 어떤 버전의 스냅샷이 가리키므로 지워지지 않는다.
- `POST .../versions/{n}/restore`의 응답은 DocumentDetail에 `restore_notes`(알림 코드 목록, 없으면 `[]`)를 더한 것이다.
  코드는 `version.category_missing`(그 버전의 카테고리가 없어져 "미분류"로 되돌림). 바뀐 것이 없으면 새 버전을 만들지 않는다.
- `POST /api/change-sets/{id}/revert`의 새 묶음은 `kind: "revert"`, `summary: "change_set.reverted"`다.

### 휴지통
- `POST /api/trash/{id}/restore`의 응답은 DocumentDetail에 `restore_detail`을 더한 것이다:
  `{ "category_changed": bool, "reason": null | "merged" | "ancestor" | "uncategorized", "original_category_id": int | null }`.
  원래 카테고리가 없어졌거나 합쳐졌으면 `category_changed`가 `true`이고 화면이 알림을 보인다.

### 논문
- 무료 공개본이 없으면 `status`는 `convert_failed`, `status_detail`은 `paper.no_open_access`, `has_original`은 `false`이고 `paper` 정보 블록은 채워진다.
  논문 정보를 못 찾으면 `status_detail`이 `paper.not_found`이고 `paper`는 `null`이다.
  그 밖의 이유 코드: `paper.pdf_too_large`, `paper.source_unavailable`, `paper.rate_limited`.
- 사람이 직접 올린 PDF는 그 논문 자료에 붙지 않고 **일반 파일처럼 새 자료가 된다**(내용이 같은 PDF가 이미 있으면 기존 자료가 쓰이고 논문 정보만 합쳐진다). 화면 안내에도 그렇게 적는다.

### 계정과 로그인
- 계정 `role`은 `owner` | `member`, `status`는 `setup_pending` | `pending` | `approved` | `rejected` | `suspended` | `deleted`다. 세션의 `user.role`도 같은 `role` 값이다.
- 팀원은 연속 5번 틀리면 5분, 소유자는 틀릴 때마다 기다리는 시간(2·4·8…초, 최대 30초)이 늘어난다. 둘 다 HTTP 401 `auth.locked`이고
  `detail`은 `{ "retry_after_seconds": 초, "delay": true | false }`다(소유자 지연은 `delay: true`). 화면은 남은 초를 보여 준다.
- `request.missing_header`(상태 변경 요청에 `X-Requested-With`가 없음), `request.bad_host`, `request.bad_origin`은 403이다.
  `auth.mode_disabled`(계정 없이 쓰는 모드에서 가입·로그인)는 404, `account.invalid_state`는 409다.

### 자료와 검색
- `GET /api/documents?category_id=&include_descendants=true`: 그 카테고리와 아래 카테고리의 자료(`total`도 같은 범위).
- `GET /api/audit?actor=user|ai|system&login_id=&action=&document_id=`: `actor`는 행위자 종류, 로그인 ID는 `login_id`. 잘못된 `actor`는 400 `audit.invalid`.
- 변경 로그 `action` 전체: `document.created|updated|deleted|restored|purged|converted|analyzed|retried|reanalyze_requested|version_restored`,
  `category.created|merged|renamed|reviewed|deleted`, `account.requested|approved|rejected|setup_completed|login_locked`,
  `change_set.reverted`, `paper.fetched|merged|metadata_only`, `backup.requested|created|restored`, `galaxy.relayout`, `settings.changed`.
- `GET /api/documents/{id}`의 `quality_note`는 이유 코드(예: `convert.short`)일 수 있고 화면이 문장으로 바꾼다.

### 상태와 전체 구조
- `GET /api/status`의 `ai.reason`: `null` | `ai.no_token` | `ai.quota` | `ai.login_failed` | `ai.member_disabled`. 토큰이 없으면 항상 `ai.no_token`이 먼저다.
- 화면은 이 주소를 **한 곳에서만** 4초마다 묻고(여러 화면이 구독해도 요청은 하나), 탭이 숨겨져 있으면 쉰다.
- `GET /api/galaxy`: `layout_version`은 별 자리 중 가장 큰 값(없으면 1, 다시 배치하면 올라간다). 아직 자리가 없는 별은 `pending: true`이고
  분류된 별 전체 묶음 바깥의 고리(반지름은 묶음 반지름에 맞춰 정하고 최소 약 1000)에 자료 번호로 정한 자리에 놓인다. `color_index`는 0~9(팔레트 10색)이다.
- `Category.color_index`와 `CategoryRef.color_index`도 0~9다.

### 서버가 돌려줄 수 있는 오류 코드 전체
`upload.empty|too_large`, `url.invalid|blocked`, `memo.empty`, `document.not_found|duplicate|in_trash|conflict|busy|invalid`, `job.not_found`,
`category.not_found|not_empty|protected`, `version.not_found`, `change_set.not_found|already_reverted`, `cursor.invalid`, `search.invalid`, `question.invalid`,
`request.invalid|bad_host|bad_origin|missing_header|not_found|method_not_allowed`, `auth.required|forbidden|bad_credentials|pending|rejected|locked|id_taken|too_many_requests|login_id_invalid|mode_disabled`,
`password.too_short|too_long`, `setup.bad_code`, `account.not_found|invalid_state`, `audit.invalid`, `backup.dump_failed|invalid|not_found|restore_failed`, `ai.unavailable|quota_exceeded|member_disabled`.
문서의 `status_detail` 이유 코드: `ai.no_token|quota|login_failed|member_disabled`, `convert.unsupported|timeout|failed|encrypted|corrupt|encoding|error|memory|scanned|short|hwp_failed|hwpx_failed|archive_too_large`,
`fetch.failed|blocked|empty|timeout|too_large`, `paper.no_open_access|not_found|pdf_too_large|source_unavailable|rate_limited`. 화면은 모두 문장으로 바꾼다(한국어·영어).

## Yggdrasil Diff (FR100~FR109)

| 요청 | 설명 | 응답 |
|---|---|---|
| `GET /api/yggdrasil/overview` | 첫 화면(카테고리가 가지인 나무)의 카테고리별 자료 수·변경 수 | 200 Overview |
| `GET /api/yggdrasil/tree` | 나무를 그릴 자료. 쿼리 `limit_per_document`(기본 30, 최대 100), `max_documents`(기본 200), `category_id`(그 카테고리와 아래의 자료만), `direct_category_ids`(쉼표로 이은 카테고리 번호, 최대 50개, 중복은 한 번: 그 카테고리에 **바로 든** 자료만 주고 가지는 그 카테고리 자신, id 오름차순. 이 값이 있으면 `category_id`·`max_documents`는 쓰지 않는다. 없는·지운 번호는 건너뛴다. `total_documents`는 그 카테고리들에 바로 든 자료 전체 수), `max_per_category`(`direct_category_ids`와 함께, 카테고리마다 따로 변경이 많은 순·같으면 최근 순으로 고를 수. 1~80, 기본 12, 벗어나면 잘라 맞춤) | 200 Tree / 400 `request.invalid`(`direct_category_ids`가 숫자가 아니거나 50개 초과) / 404 `category.not_found` |
| `GET /api/yggdrasil/log` | 변경 목록(최근 것부터). 쿼리 `document_id`, `category_id`, `actor`(`user`·`ai`·`system`), `limit`(기본 50), `cursor` | 200 `{ "items": [Commit], "next_cursor": null }` |
| `GET /api/yggdrasil/diff` | 두 변경 사이의 차이. 쿼리 `document_id`, `to`(커밋 번호), `from`(생략하면 `to`의 바로 앞) | 200 Diff / 404 `commit.not_found` |
| `GET /api/yggdrasil/storage` | 저장 공간 | 200 Storage |
| `POST /api/documents/{id}/revisions` | 고친 파일을 새 버전으로 올리기. 폼 필드 `file`. 선택 폼 항목 `authored_at`, `note`, `analyze`(아래 "가져온 이력", 소유자만) | 200 DocumentDetail / 400 `request.invalid` / 403 `auth.forbidden` / 409 `revision.unchanged` / 409 `document.duplicate`(다른 자료와 내용이 같음) / 413 `upload.too_large` |
| `GET /api/documents/{id}/revisions/{commit_id}/original` | 그 변경 시점의 원본 파일 | 파일 / 404 `commit.not_found`, `revision.no_original` |

**가져온 이력 (FR114)**: 위 두 올리기 요청에 더하는 선택 폼 항목. **셋 중 하나라도 주면 소유자만** 쓸 수 있다(팀원은 403 `auth.forbidden`). 빈 값은 주지 않은 것으로 본다.

| 항목 | 뜻 |
|---|---|
| `authored_at` | 그 변경이 원래 일어난 때. ISO 8601이고 시간대가 있어야 한다(예 `2026-08-15T19:10:00+09:00`, `...Z`). 형식 오류이거나 지금 + 5분보다 뒤면 400 `request.invalid` |
| `note` | 그 변경의 메모. 제어 문자를 빼고 앞뒤 공백을 자른 뒤 200자까지. 넘으면 400 `request.invalid` |
| `analyze` | `"false"`면 변환·색인까지만 하고 AI 정리를 넣지 않는다(상태 `done`, 요약·분류는 그대로). 생략하거나 `"true"`면 지금처럼. 다른 값은 400 `request.invalid` |

- `files` 요청에 주면 함께 올린 모든 파일에 똑같이 적용한다. 이미 있는 자료(`duplicate`·`in_trash`)에는 표시를 만들지 않는다.
- 변경 로그(감사 기록)의 시각은 항상 실제 시각이다. `document.created`·`document.revision_uploaded`의 `detail`에 `authored_at`·`note`가 함께 남는다.
- `analyze=false`로 끝난 자료는 `POST /api/documents/{id}/reanalyze`로 나중에 정리할 수 있다.

**분류 뿌리와 제목 (FR116, FR117)**: `POST /api/documents/files`에만 더하는 선택 폼 항목 둘. **소유자만** 쓴다(팀원은 403 `auth.forbidden`). 빈 값은 주지 않은 것으로 본다. 설계는 `docs/IMPORT.md` 6절.

| 항목 | 뜻 |
|---|---|
| `category_root` | 맨 위부터의 이름을 ` > `로 이은 글(예 `학습 > 텍스트 처리`). 이름마다 앞뒤 공백을 자르고 1~30자, 단계 수는 1 이상 `category_max_depth`(기본 4) 이하. 빈 단계나 "미분류"이면 400 `request.invalid`(`detail.field`=`category_root`). 없는 카테고리는 서버가 만든다 |
| `title` | 자료의 제목. 제어 문자와 앞뒤 공백을 빼고 120자까지. 비거나 넘으면 400 `request.invalid`(`detail.field`=`title`). **한 요청의 파일이 둘 이상이면 400 `request.invalid`**(`detail.field`=`title`) |

- 자료는 올리자마자 뿌리 카테고리에 놓인다(미분류가 아니다. `analyze=false`여도 같다). 카테고리는 잠기지 않으므로 AI 정리는 뿌리 **안에서** 더 아래로 옮길 수 있고, 뿌리 밖으로는 못 옮긴다(서버가 강제한다). 카테고리 자동 재정리도 뿌리를 넘기지 않는다.
- `title`을 주면 처음부터 그 제목이다(변경 이력에 "제목을 고침"이 생기지 않는다). 잠그지 않으므로 AI 정리가 나중에 바꿀 수 있다.
- 이미 있는 자료(`duplicate`·`in_trash`)는 아무것도 바꾸지 않는다. 틀린 값은 아무것도 저장하기 전에 거절한다.

**Commit**

```json
{
  "id": "a1b2c3d",
  "document_id": 12,
  "document_title": "브랜드 리뉴얼 사례 모음",
  "seq": 3,
  "version_no": 2,
  "is_head": false,
  "at": "2026-12-01T01:23:45Z",
  "recorded_at": null,
  "note": null,
  "actor": { "kind": "user", "login_id": "owner" },
  "action": "edited",
  "fields": ["title", "body_markdown"],
  "added_lines": 2,
  "removed_lines": 1,
  "has_original": true,
  "restore_version_no": 3,
  "document_language": "python"
}
```

- `seq`는 그 자료 안에서의 순서(1부터, 오래된 것이 1). `version_no`는 그 변경 직전 모습을 담은 버전 번호이고 처음 넣은 변경(`created`)은 `null`이다. `version_no`는 "이 변경 직전"의 버전이라 이 변경의 상태로 되돌리는 데는 쓸 수 없다.
- `restore_version_no`: **이 변경 직후의 모습**을 담은 버전 번호(같은 자료의 다음 변경의 `version_no`). 가장 최근 변경(HEAD)은 `null`(지금 모습 그대로라 되돌릴 것이 없다). 화면은 `POST /api/documents/{id}/versions/{restore_version_no}/restore`를 부른다.
- `document_language`: 코드·설정 파일에서 변환된 자료(그 변경 시점의 원본 파일 확장자 기준)의 언어 이름(예: `"python"`), 아니면 `null`.
- `action`: `created` | `edited` | `analyzed` | `revision_uploaded` | `restored` | `reverted`
- `fields`: `title` | `summary` | `keywords` | `category` | `body_markdown` | `original`
- `note`: 가져온 이력에서 붙인 메모(없으면 `null`). `recorded_at`: `at`을 원래 시각(`authored_at`)으로 바꿔 보여 준 변경에만 **실제로 넣은 시각**이고, 아니면 `null`. 표시에 `authored_at`이 있으면 `at`은 그 시각이다(UTC로 바꿔 초까지). 변경 번호(`id`)에는 시각과 메모가 들어가지 않는다.
- 한 자료 안의 순서(`seq`)는 넣은 순서 그대로다. 변경 목록은 `at` 기준 최근 것부터이고, 같은 `at`이면 자료 번호·`seq`가 큰 것부터다. `cursor`는 마지막 줄의 (`at`, 자료 번호, `seq`)를 가리키므로 원래 시각으로 끼어드는 변경이 있어도 페이지 사이에 빠지거나 겹치는 줄이 없다.
- `GET /api/yggdrasil/log?category_id=`는 그 카테고리 아래 카테고리의 자료도 포함한다.
- `added_lines`, `removed_lines`는 본문 기준이다. 본문이 안 바뀌었으면 둘 다 0이다.

**Overview**

```json
{
  "generated_at": "2026-12-01T01:30:00Z",
  "categories": [
    { "id": 1, "parent_id": null, "name": "학습", "color_index": 2, "documents": 165, "commits": 812 }
  ]
}
```

- 지워지지 않은 **모든 카테고리**를 id 오름차순으로 준다(자료가 0이어도. "미분류"도 하나다).
- `documents`: 그 카테고리와 **모든 아래 카테고리**에 든, 휴지통에 없는 자료 수. 지운 카테고리 아래는 세지 않는다(`log?category_id=`와 같다).
- `commits`: 그 자료들의 변경 수 합. `GET /api/yggdrasil/log?category_id=`를 끝까지 넘겨 받은 건수, `GET /api/yggdrasil/tree?category_id=`(`max_documents`가 충분할 때)의 자료별 `total_commits` 합과 같다. 본문 지문만으로 세므로 본문을 읽지 않는다.
- 인증·권한은 다른 Yggdrasil 읽기와 같다(accounts 모드에서 로그인 없으면 401 `auth.required`).

**Tree**

```json
{
  "generated_at": "2026-12-01T01:30:00Z",
  "total_documents": 132,
  "shown_documents": 132,
  "branches": [
    {
      "category": { "id": 3, "name": "마케팅", "color_index": 2 },
      "documents": [
        { "document": { "id": 12, "title": "브랜드 리뉴얼 사례 모음", "kind": "file", "language": null, "category_path": ["마케팅", "브랜딩 사례"] }, "total_commits": 5, "commits": [ ] }
      ]
    }
  ],
  "storage": { }
}
```

- 트리의 자료 `document`에는 `kind` 옆에 `language`(코드·설정 파일 자료의 언어 이름, 아니면 null)가 있다.
- `branches`는 맨 위 카테고리별이다(아래 카테고리의 자료도 그 가지에 든다). "미분류"도 가지 하나다.
- `category_id`를 주면 그 카테고리와 아래의 자료만 담고, `branches`는 **그 카테고리의 바로 아래 카테고리별**이다(그 카테고리에 바로 든 자료는 그 카테고리 이름의 가지 하나). 없는 카테고리면 404 `category.not_found`.
- 자료가 `max_documents`보다 많으면 **변경이 많은 자료부터, 같으면 최근에 바뀐 것부터** 고른다. `total_documents`·`shown_documents`는 필터 안에서의 수다.
- 자료 안의 `commits`는 오래된 것부터다. `limit_per_document`를 넘으면 최근 것만 주고 `total_commits`로 전체 수를 알린다.
- `storage`는 아래 Storage와 같다.

**Diff**

```json
{
  "document_id": 12,
  "from": { },
  "to": { },
  "fields": [ { "field": "title", "before": "옛 제목", "after": "새 제목" } ],
  "body": {
    "comparable": true,
    "added": 2,
    "removed": 1,
    "truncated": false, "old_total_lines": 20, "new_total_lines": 21,
    "hunks": [
      { "old_start": 10, "old_lines": 7, "new_start": 10, "new_lines": 8,
        "lines": [ { "op": " ", "old_no": 10, "new_no": 10, "text": "그대로인 줄" }, { "op": "-", "old_no": 11, "new_no": null, "text": "지워진 줄" }, { "op": "+", "old_no": null, "new_no": 11, "text": "더해진 줄" } ] }
    ]
  }
}
```

- `from`과 `to`는 Commit이다. 처음 넣은 변경의 차이는 `from`이 `null`이고 본문 전체가 더해진 줄로 온다.
- `fields[]`의 값 모양: `title`·`summary`는 문자열 또는 null, `keywords`는 문자열 배열, `category`는 맨 위부터의 이름 배열(`["마케팅", "브랜딩 사례"]`, 미분류는 빈 배열), `original`은 `{ "name": "a.pdf", "size_bytes": 1234, "hash": "앞 12글자" }` 또는 null. `body_markdown`은 `fields`에 나오지 않는다(`body`가 그 변경이다).
- `body.old_total_lines`, `body.new_total_lines`: 비교한 두 본문의 전체 줄 수(마지막 묶음 뒤에 접힌 줄 수를 알리는 데 쓴다). 글이 없으면 0.
- `op`: `" "`(그대로) | `"-"`(지워짐) | `"+"`(더해짐). 그대로인 줄은 바뀐 곳 앞뒤 3줄만 온다.
- 비교할 글이 없으면 `comparable`이 `false`이고 `hunks`는 빈 목록이다. 5,000줄을 넘으면 잘라서 주고 `truncated`가 `true`다.

**Storage**

```json
{ "objects": 240, "full_objects": 31, "delta_objects": 209, "raw_bytes": 5242880, "stored_bytes": 734003, "saved_ratio": 0.86, "deduplicated": 17, "originals": { "files": 132, "bytes": 88080384 } }
```

- `raw_bytes`는 모든 버전을 전체본으로 따로 저장했을 때의 크기, `stored_bytes`는 실제 저장 크기다. `saved_ratio` = 1 − stored/raw. `deduplicated`는 내용이 같아서 새로 저장하지 않은 횟수다.

## 작업 종류 보충 2

| 종류 | 줄 | 누가 넣는가 | 하는 일 |
|---|---|---|---|
| `gc_objects` | ingest | 휴지통 비우기 뒤, 하루 한 번 | 아무도 쓰지 않는 객체와 그 지문의 변경 줄 수(`diff_stats`) 지우기 |
| `fill_diff_stats` | (작업 줄이 아니라 worker 예약 고리) | worker 가 켜질 때와 그 뒤 1분마다, 20초 한도 | 아직 세지 않은 변경의 더해진·지워진 줄 수를 세어 `diff_stats`에 넣기 |

