# 버그 수정 기록

코드 리뷰나 테스트에서 찾은 버그를 고칠 때마다 **증상 · 원인 · 수정 · 검증**을 적는다. 새 기록은 위에 쌓는다.

## 기록 양식

### YYYY-MM-DD 한 줄 제목

- **증상**: 화면에서 또는 테스트에서 무엇이 어떻게 보였나
- **원인**: 왜 그랬나
- **수정**: 무엇을 어떻게 고쳤나 (커밋 해시)
- **검증**: 어떤 테스트·명령으로 고쳐진 것을 확인했나

---

### 2026-12-01 "이 버전으로 되돌리기"가 본문·원본 파일·분류 이유를 되돌리지 않음

- **증상**: 파이썬 파일(V1)을 올리고 AI가 정리한 뒤, 새 버전(V2)을 올려 AI가 다시 정리했다. 변경 목록의 맨 처음 변경(`created`)의 `restore_version_no`로 되돌렸더니 제목·요약·분류만 돌아가고 **본문과 원본 파일은 V2 그대로**였다. 한 번도 없었던 모습이 된다. 분류도 "미분류"인데 "분류 이유"에는 AI가 나중에 붙인 문장이 남았다.
- **원인**: 되돌리기(`plan_restore`, `VersionService.restore`)는 그 버전 스냅샷에 **있는 칸만** 되돌린다. 본문을 모르는 쪽(AI 정리)이 만든 스냅샷에는 `body_markdown`이 없고, `original`은 새 버전 올리기만 적는다. 그래서 그 뒤 변경에서 본문·원본이 바뀌었어도 그대로 두었다. 같은 스냅샷에서 시점의 값을 구하는 Yggdrasil 변경 목록(`commits._states`)은 "뒤 스냅샷 가운데 가장 가까운 값"으로 채워 맞게 나왔다(규칙이 두 군데에서 따로 놀았다). 분류 이유는 AI 정리가 남기는 스냅샷에만 들어 있었고(`snapshot_of`에는 없음) `plan_restore`가 읽지 않았다.
- **수정**: 채움 규칙을 `domain/versions.py`의 순수 함수 `fill_snapshots`/`snapshot_at`으로 두고 `commits._states`와 `VersionService.restore`가 함께 쓴다. `plan_restore`는 원본이 다르면 `plan.original`과 `changed`의 `original`을 채우고(본문이 같아도 건너뛰지 않음), `category_reason`이 스냅샷에 있으면(없던 시점의 null 포함) 되돌린다. 되돌릴 때 원본 정보는 `set_original(..., reconvert=False)`로 되돌린다(상태·다시 변환 없이, 글은 스냅샷 것을 그대로 씀). 되돌리기 직전 스냅샷에 `original`을 넣고, `snapshot_of`가 `category_reason`도 담는다. 계약 문서(`API_CONTRACT.md`, `YGGDRASIL_DIFF.md`)를 먼저 고쳤다.
- **검증**: 새 테스트가 고치기 전 실패(본문이 V2 그대로)하고 고친 뒤 통과한다: 채움 규칙·계획 단위 테스트, 가짜 저장소 서비스 테스트(처음 변경으로, 새 버전 변경으로 되돌리기, 원본만 다른 경우), PostgreSQL 통합 테스트(`test_restore_first_change_returns_to_the_state_right_after_upload`). 단위·lint·통합 결과는 `DEVELOPMENT_LOG.md`에 적었다.

---

### 2026-12-01 답변이 문서에 없는 설명을 덧붙임 (바깥 지식)

- **증상**: 실제 Claude로 "교착 상태는 어떻게 피할 수 있어?"를 물으니 자료에는 "네 가지 조건이 모두 성립하면 교착 상태가 생긴다. 은행원 알고리즘으로 피할 수 있다."만 있는데 답이 네 조건의 이름(상호 배제, 점유와 대기, 비선점, 환형 대기)까지 나열했다. 인용은 유효해서 검증을 통과했다.
- **원인**: 답변 지침이 "Do not use outside knowledge" 한 마디뿐이었고, 코드 검사는 인용이 원문에 있는지만 봤다. 답 글 자체가 인용한 글 안에 머무는지는 아무도 보지 않았다.
- **수정**: (1) 지침: 답의 모든 문장은 조각이 뒷받침해야 하고, 맞는 상식이라도 사실·이름·숫자·목록·설명을 보태지 말며, 일부만 답하면 문서가 말한 것과 "그 이상은 없다"를 말하게 했다. (2) `domain/grounding.py`: 답의 낱말 안 두 글자 묶음 중 인용한 조각과 질문에 없는 비율(말투 어미는 제외)이 40%를 넘고 6개 이상이면, 답을 통과한 인용 글로 줄여 저장한다(인용은 그대로). 한계: 근거 글에 이미 있는 낱말만 써서 지어낸 말, 짧은 덧붙임, 40% 아래의 덧붙임은 못 잡는다. 말바꿈이 심한 맞는 답은 인용 글로 줄어들 수 있다(틀린 답은 되지 않는다). 1차 방어는 지침이다.
- **검증**: 실패하는 테스트를 먼저 넣었다(`test_answers.py` 덧붙임 답이 인용 글로 줄어듦). `test_grounding.py`에 덧붙인 답 2개는 거절, 맞는 한국어 답 5개(~습니다체, ~다체, 인용 그대로, "문서에 없다" 꼬리, 두 문장 말바꿈)는 통과함을 확인했다. 실제 Claude는 시험에서 부르지 않았으므로 지침 효과는 실제로 확인하지 못했다.

---

### 2026-12-01 화면이 서버 응답과 어긋남: 버전 규칙, 코드가 그대로 보임, 오류 문구 없음 (fix/contract-alignment)

- **증상**: 진짜 서버와 화면을 처음 맞춰 보니 (1) 변경 묶음에 `document.analyzed` 같은 코드가 그대로 보였다. (2) 버전 목록이 "본문" 대신 `body_markdown`을 보였고, AI가 남긴 버전을 견주면 본문 줄이 늘 "달라짐"이었으며, 가장 위 버전의 되돌리기 버튼이 없었다. (3) `document.busy`, `cursor.invalid`, `convert.*`, `fetch.*`, `paper.*` 등 34개 오류 코드가 "알 수 없는 오류"로 보였고 품질 안내는 `convert.short`로, 변경 이력은 `galaxy.relayout`로 보였다. (4) 소유자 로그인 지연(`auth.locked`)이 기다릴 시간 없이 "계정이 잠겼습니다. 소유자에게 문의"로 나왔다. (5) 버전 되돌리기의 `restore_notes`와 휴지통 복원의 `restore_detail`을 보여 주지 않았다.
- **원인**: 화면은 가짜 서버만 보고 만들어서 "버전 N = 바꾼 뒤의 모습, 필드 이름은 body, 요약은 문장, 오류 코드는 문서에 있는 것만"이라고 가정했다. 서버는 N번째 변경 "전"의 모습을 쌓고(AI 정리 버전에는 본문 칸이 없음), 코드를 주며, 문서보다 많은 오류 코드를 낸다.
- **수정**: 가짜 서버와 화면을 서버 규칙(버전 N = 변경 전 모습, `body_markdown`, 요약·`kind` 코드, `restore_*`)에 맞췄고, 오류 코드·변경 로그 행동 전부에 한국어·영어 문구를 넣었다. `auth.locked`는 `retry_after_seconds`로 초를 보여 준다. `docs/API_CONTRACT.md`에 확정한 규칙을 적었다. (커밋 65d5dac, f7eed0e)
- **검증**: 서버 응답을 기록한 `frontend/tests/fixtures/server/*.json`(진짜 서버 + PostgreSQL에서 만든 것)을 진짜 `httpApi`와 홈·검색·자료·버전·논문·카테고리·은하·변경 이력·휴지통·팀·변경 묶음 화면에 먹이는 `tests/server-fixtures.test.tsx` 17개. 진짜 스택(docker, 포트 8013) 브라우저에서 버전 칸의 "제목, 본문"·"바로 전 모습", 품질 안내 문장, 변경 이력 문장을 확인했다.

---

### 2026-12-01 `GET /api/status` 요청이 같은 순간에 여러 개 나가고 숨은 탭에서도 계속 나감 (fix/contract-alignment)

- **증상**: 브라우저에서 같은 `/api/status` 요청이 같은 순간에 여러 개 나갔다. 처리 중인 자료가 있으면 2초마다 목록과 카테고리를 함께 다시 읽었다.
- **원인**: 구독하는 곳마다 `useLoad`+`usePolling`을 따로 돌렸다(여섯 곳이면 6배, StrictMode에서는 처음에 2배). 숨은 탭에서도 물었고, 앞 요청이 끝나기 전에도 다음 요청을 보냈다.
- **수정**: 하나로 모은 `StatusPoller`/`useStatus`(간격마다 한 번, 진행 중 요청 공유, 값이 같으면 화면 갱신 안 함, 구독자 없으면 멈춤, 숨은 탭에서는 쉬고 다시 보이면 바로 한 번). `usePolling`도 숨은 탭에서 쉬고 앞 호출이 끝나기 전에는 건너뛴다. 홈은 카테고리를 처리가 모두 끝났을 때만 다시 읽는다. (커밋 9ffc788)
- **검증**: `tests/status-poller.test.tsx` 4개(구독자 6개에서 처음 12회 → 1회, 1초에 42회 → 약 6회, 숨은 탭에서 0회, 구독자가 없으면 0회). 진짜 스택 브라우저에서 48초 동안 `/api/status` 12번(4초마다 한 번)을 확인했다.

---

### 2026-12-01 검색에서 관계없는 자료가 뜻 유사도만으로 붙음 (fix/contract-alignment)

- **증상**: 관계없는 자료 셋에서 "교착 상태"를 찾으면 정답이 1등이어도 관계없는 자료가 "보통" 일치로 2등에 붙었다. 한 글자 "법"은 그 글자가 없는 자료 두 건을 돌려줬다.
- **원인**: 뜻 검색에 유사도 0.40 기준값뿐이었다. 이 모델은 파일 이름만 있는 조각과 제목만 있는 빈 조각("허브")에 어떤 검색어에서도 0.7~0.95를 줘서 기준값으로는 거를 수 없었다.
- **수정**: 일반 규칙 셋 — 두 글자 이하 검색어는 뜻 검색 없음, 본문 15자 미만 조각은 뜻 후보에서 제외, 키워드로 걸리지 않은 자료는 0.50 이상이고 뜻 1등과의 차이 0.12 이내일 때만. 질문별 예외 없음. 값과 이유는 `backend/tests/eval/RESULTS.md`. (커밋 05a1b82)
- **검증**: `tests/unit/application/test_search_noise.py`(가짜 숫자로 "관계없는 검색어는 아무것도 못 찾는다" 등 8개, 고치기 전 규칙이 없어 실패하는 시나리오), `scripts/test.sh fr20`(진짜 모델) hit@5 20/20 유지·관계없는 검색어 결과 75 → 46건(남은 것은 키워드 일치). 진짜 스택에서 "교착 상태" 1건만, "법" 0건.

---

### 2026-11-30 무시 규칙 때문에 백업 화면 파일이 Git에서 빠짐

- **증상**: 프런트 시험 파일 16개가 `Failed to resolve import ../features/backups/BackupSection`으로 실패했다. 팀 화면을 열 수 없었다.
- **원인**: `.gitignore`의 `backups/` 규칙이 `frontend/src/features/backups/` 폴더까지 무시해 `BackupSection.tsx`가 커밋되지 않았다. 작업 폴더가 사라지며 파일도 사라졌다. 규칙은 이미 저장소 맨 위 `/backups/`로 고쳐 두었다.
- **수정**: `BackupSection.tsx`를 다시 썼다(소유자용 목록·크기·시각, 지금 백업 → 작업 확인 → 목록 다시 불러오기, 복원 안내, 불러오는 중·빈 목록·오류 표시, 글은 모두 번역 파일에서). 같은 이유로 빠진 다른 파일은 없었다(타입 검사 통과, `backups`·`data`·`samples` 폴더 점검). (커밋 해시는 커밋 메시지 참고)
- **검증**: `scripts/test.sh frontend` 33개 파일·291개 시험 통과, 컨테이너에서 `npx tsc --noEmit`·`npm run build` 통과.

---

### 2026-11-30 표 규칙 빈틈: 자리 번호 겹침, 미분류 보호, 파일 지문, 로그인 ID 대소문자 (코드 리뷰)

- **증상**: 두 정리 작업이 동시에 같은 카테고리 자리 번호를 받을 수 있었다. "미분류"를 지우거나 휴지통에 넣거나 합칠 수 있었고, 시스템 카테고리를 하나 더 만들 수 있었다. 지문 없는 파일 자료를 넣을 수 있었다. `Kim`과 `kim`이 다른 계정이 될 수 있었다.
- **원인**: 0001 표 정의에 이 규칙들이 없었다. 앱 코드의 확인(잠금)만 믿었다.
- **수정**: 새 순서 파일 `0011_integrity_rules.py`(main의 0010 뒤). `categories(slot_index)` 부분 유일 색인, 시스템 카테고리 하나만(부분 유일 색인), 미분류를 지우기·휴지통·합치기·표시 떼기에서 막는 트리거, `documents`에 `CHECK (kind <> 'file' OR content_hash IS NOT NULL)`, `accounts(lower(login_id))` 유일 색인. 카테고리 만들기는 자리 번호가 겹치면(`ON CONFLICT DO NOTHING`) 다음 번호로 다시 한다(최대 5번).
- **검증**: `tests/integration/test_migration_0011.py` 5개(고치기 전 실패), `test_analyze_document.py::test_slot_collision_retries_with_the_next_slot`. `scripts/test.sh integration` 통과.

---

### 2026-11-30 데이터베이스 주소에 비밀번호를 그대로 넣음, 연결 시간 제한 없음 (코드 리뷰)

- **증상**: `POSTGRES_PASSWORD`에 `@`나 `/`가 있으면 다른 호스트로 연결하려 했다. 데이터베이스가 응답하지 않으면 `/api/health`가 오래 멈춰 있었다.
- **원인**: `settings.py`가 사용자·비밀번호를 퍼센트 인코딩하지 않고 주소에 끼웠다. 연결에 `connect_timeout`이 없었다.
- **수정**: `urllib.parse.quote(..., safe="")`로 인코딩. 조립 상자와 표 만들기의 연결에 `connect_timeout=5`.
- **검증**: `tests/unit/bootstrap/test_settings_database_url.py` 3개(고치기 전 실패). `scripts/test.sh unit` 통과.

---

### 2026-11-30 worker가 예외 하나에 통째로 멈추고, 멈출 때 작업 시도 횟수를 헛되이 씀 (코드 리뷰)

- **증상**: (1) 데이터베이스 연결이 끊겨 `claim_next`·`complete`·`fail`이 예외를 내면 그 줄의 고리가 끝나고 `asyncio.gather`가 worker 전체를 끝냈다. 예약 고리의 heartbeat 파일 쓰기 실패도 같았다. 실패한 작업의 `last_error`에는 예외 종류가 없어 `KeyError('x')`가 그냥 `'x'`로 남았다. (2) `docker compose stop`이 보내는 SIGTERM을 처리하지 않아 실행 중인 작업이 강제로 끊기고, 다시 켤 때 그 작업의 시도 횟수가 하나 늘어 있었다(3번이면 포기).
- **원인**: 줄 고리와 예약 고리에 예외 처리가 없었다. 신호 처리기가 없었고, compose에 init 과정과 기다리는 시간이 없었다.
- **수정**: `LaneRunner.run_once`가 줄 읽기·끝내기 실패를 기록하고 넘어간다. 줄 고리는 예상 못 한 오류에 늘어나는 간격(최대 30초)으로 쉬었다 다시 하고, 예약 고리도 오류를 기록하고 계속한다. 실패 글은 `예외종류: 내용`. SIGTERM·SIGINT가 오면 새 작업을 꺼내지 않고 지금 작업을 끝낸 뒤 멈춘다. `docker-compose.yml`에 `init: true`(api, worker)와 worker `stop_grace_period: 135s`.
- **검증**: `tests/unit/worker/test_worker_resilience.py` 6개(고치기 전 실패), `test_runner.py`의 실패 글 기대값을 바꿨다. `scripts/test.sh unit` 통과.

---

### 2026-11-30 변환을 끝내 포기한 자료가 파일 이름으로도 찾히지 않음 (도메인 리뷰 반영 중 발견)

- **증상**: 변환기가 세 번 모두 예상 못 한 오류로 죽으면 자료는 `convert_failed`가 되지만 조각이 하나도 없어 파일 이름으로 검색되지 않았다(FR03 위반).
- **원인**: `IngestPipeline._finish_failed`가 상태만 바꾸고 색인(메타 조각)을 만들지 않았다.
- **수정**: 포기하기 전에 색인을 한 번 돌려 메타 조각(파일 이름)을 만든다. 색인이 실패해도 상태는 바꾼다.
- **검증**: `tests/unit/application/test_pipeline_merge.py::test_giving_up_after_a_crash_still_leaves_the_meta_chunk`(고치기 전 실패).

---

### 2026-11-30 경로에 NUL 바이트가 있으면 500 (코드 리뷰, 검색·AI 줄이 합치며 수정)

- **증상**: `GET /%00`이 500 Internal Server Error였다. 경로 넘어가기 시험은 "비밀 글이 안 보인다"만 확인해서 500이어도 통과했다.
- **원인**: 화면 파일을 찾을 때 `Path.resolve()`가 NUL 바이트에서 `ValueError`를 냈고 아무도 잡지 않았다.
- **수정**: `adapters/inbound/http/app.py`에서 쓸 수 없는 경로는 파일이 아닌 것으로 보고 첫 화면(index.html)을 준다. 화면 빌드가 없으면 404. 같은 커밋에서 요청 검사 403과 `/api` 404를 약속 모양 `{"error": {"code", "detail"}}`로 바꾸고, `/api` 자체·HEAD·입력 형식 오류(400 `request.invalid`)도 같은 모양으로 맞췄다.
- **검증**: `tests/unit/adapters/test_http_app.py`의 `test_nul_byte_in_path_does_not_crash`(고치기 전 실패), 경로 넘어가기 시험은 이제 상태 200과 본문(index.html)을 확인한다. `scripts/test.sh unit` 통과.

---

### 2026-11-30 작업을 끝내면 처리기가 저장한 답변 결과가 지워짐 (두 작업 줄을 합치며 발견)

- **증상**: AI 답변 작업이 `done`이 되어도 `GET /api/jobs/{id}`의 `result`가 `null`이었다.
- **원인**: 답변 처리기(검색·AI 줄)는 `jobs.result`에 답을 저장하고 정상으로 돌아오는데, 줄 처리기가 부르는 `PgJobRepository.complete`(변환 줄)가 `result = NULL`로 덮어썼다. 두 줄을 따로 만들 때 서로의 약속을 몰랐다.
- **수정**: `complete`가 `result = COALESCE(새 결과, 기존 결과)`로 쓴다. 결과를 넘기지 않으면 처리기가 저장한 것을 그대로 둔다.
- **검증**: `tests/integration/test_merge_fixes.py::test_completing_a_job_keeps_the_result_a_handler_stored`(고치기 전 실패). `scripts/test.sh integration` 통과.

---

### 2026-11-30 순수 도메인 모듈 코드 리뷰 지적 9건 (chunking·citations·bigrams·galaxy_layout·ranking·document_status)

- **증상**: (1) 제목 줄 뒤에 공백이 2,000개면 조각내기가 약 1분 걸려 워커 전체가 멈췄고 `# C#`의 `#`이 사라졌다. (2) 코드 블록 안 `#` 줄이 블록을 쪼갰다. (3) 겹침이 다음 조각에 공백 없이 붙어 "항목5브랜드" 같은 가짜 낱말이 생겼다. (4) 제목은 AI 메타 조각이 생기기 전까지 검색되지 않았고 본문 없는 제목은 조각이 없었다. (5) `a, b, c, d, e`가 최소 길이를 통과했다. (6) 힌디어·태국어 낱말이 한 글자씩 끊겼다. (7) NaN/무한대 임베딩이 `(nan, nan, nan)`을, `1e-200` 임베딩이 오류를 냈고 카테고리 70번 이후 중심이 "처리 중" 고리와 겹쳤다. (8) 같은 조각을 두 번 넘기면 적중 2건으로 세어 점수가 틀렸다. (9) 재시도·재시작 복구에 필요한 상태 전이가 막혀 있었다(`indexing -> queued` 등).
- **원인**: (1) 제목 정규식의 `.*?\s*#*\s*$` 되돌아가기. 닫는 `#`을 공백 확인 없이 뗌. (2) 울타리 상태를 보지 않음. (3) `prev[-overlap:] + piece`. (4) 제목이 `heading_path`에만 있음. (5) 최소 길이를 정리 전 글자 수로 잼. (6) 결합 문자(범주 M)를 구분자로 취급. (7) 크기 0·비유한 검사 부족, 고리 반지름 500 고정. (8) 객체 동일성(`is`) 비교. (9) 전이표에 없음.
- **수정**: chunking은 되돌아가지 않는 정규식 + 파이썬으로 닫는 `#` 처리, 울타리 추적, 겹침 앞 공백 한 칸(채움 한도 1 감소), `Chunk.index_text` 추가, 제목만 있는 구역도 조각 생성. citations는 정리 후 길이 검사. bigrams는 L·N·M 유지. galaxy_layout은 비유한·0·오버플로 노름이면 해시 배치, 고리 반지름 1000. ranking은 `chunk_id`로 중복 제거. document_status는 전이 추가와 문서화. (커밋은 `git log fix/review-domain` 참고)
- **검증**: 각 버그마다 먼저 실패하는 테스트를 `(RED)` 커밋으로 넣고(신규 15개 실패 확인) 수정 뒤 `scripts/test.sh unit` 178개 통과, `scripts/test.sh lint` 4개 계약 유지.

---

### 2026-11-30 은하 화면의 문구 두 군데가 언어 파일을 거치지 않음 (화면 가지를 합친 뒤 테스트에서 발견)

- **증상**: 화면 가지와 은하 가지를 합친 뒤 `scripts/test.sh frontend`에서 2개가 실패했다. "코드에 쓴 번역 키가 한국어 파일에 있다"는 검사가 `galaxy.relayout_failed`, `galaxy.relayout_timeout`을 못 찾았고, "화면 코드에 한글 문장을 직접 쓰지 않는다"는 검사가 `galaxy/core/labels.ts`를 잡았다.
- **원인**: 두 가지를 따로 만들 때 은하 쪽에는 이 검사가 없었다. (1) 다시 배치가 실패했을 때 던지는 오류 문구를 번역 키처럼 생긴 글자로 써 두었는데 그 키는 언어 파일에 없었다. 화면은 다른 키(`galaxy.controls.relayoutFailed`)를 보여 주므로 눈에 띄지 않았다. (2) 범례의 "기타"를 코드에 기본값으로 적어 두어서, 영어 화면에서도 부르는 쪽이 이름을 넘기지 않으면 한글이 나올 수 있었다.
- **수정**: 오류 문구를 키처럼 보이지 않는 글자로 바꿨다. 범례 이름은 기본값을 없애고 부르는 쪽이 언어 파일에서 넘기게 했다. 성능 시험용 가짜 별 이름(`galaxy/core/fake.ts`)은 한글 검사에서 뺐다(가짜 서버의 예시 자료와 같은 취급).
- **검증**: `scripts/test.sh frontend` → 17개 파일, 130개 통과. 컨테이너 안 `npm run build` 성공.

---

### 2026-11-30 은하 첫 화면이 너무 멀리서 시작함 (은하 화면 작업 중 발견)

- **증상**: `/galaxy?demo=5000`을 열면 별 무리가 화면의 3분의 1 크기로만 보였다(전체가 들어오되 너무 작음).
- **원인**: 카메라 거리를 별을 넣는 순간 계산하는데, 그때 캔버스 크기가 아직 정해지기 전이라 가로세로 비율이 틀렸다. 이후 화면 크기가 잡혀도 거리를 다시 계산하지 않았다.
- **수정**: 사용자가 카메라를 아직 만지지 않았다면 화면 크기가 바뀔 때마다 전체가 들어오는 거리로 다시 놓는다(`pristine` 표시). 만진 뒤에는 건드리지 않는다. 같은 커밋에서 별 크기 상한을 40px에서 22px로 줄이고 검색 입력의 중복된 지우기 버튼을 숨겼다.
- **검증**: 컨테이너에서 빌드한 화면을 열어 1,000개·5,000개 모두 무리가 화면에 알맞게 들어옴을 눈으로 확인. `scripts/test.sh frontend` 통과.

### 2026-11-30 PDF 변환이 메모리 제한 안에서 죽거나 60초를 넘김

- **증상**: 변환 자식 프로그램(메모리 1GB 제한)에서 PDF가 `pthread_create failed ... Cannot allocate memory`로 실패했고, 제한 없이는 60초를 넘기는 경우도 있었다.
- **원인**: `pymupdf4llm` 2.x가 레이아웃 분석용 onnxruntime을 불러 스레드 풀을 크게 잡는다. 주소 공간 제한(RLIMIT_AS)과 맞지 않는다.
- **수정**: `pymupdf4llm.use_layout(False)`로 글자 추출만 쓴다(`converters/readers.py`).
- **검증**: `tests/integration/test_converters.py::test_pdf`가 1GB 제한 안에서 통과(변환 약 0.2초).

### 2026-11-30 자료 저장소 `list` 메서드가 `list[dict]` 표기를 가려 서버가 켜지지 않음

- **증상**: `TypeError: 'function' object is not subscriptable`로 앱 가져오기에서 실패했다.
- **원인**: 클래스 안에 `list` 메서드를 정의한 뒤 같은 클래스의 다음 메서드 반환 표기 `list[dict]`가 그 메서드를 가리켰다.
- **수정**: `from __future__ import annotations`를 더했다(`postgres/documents.py`).
- **검증**: `scripts/test.sh unit` 전체가 다시 통과.

