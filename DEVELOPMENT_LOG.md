# 개발 기록

단계가 끝날 때마다 한 것, 확인한 것, 남은 것을 적는다. 새 기록은 위에 쌓는다.

## 단계 3·4·5. 검색과 AI 작업 줄 (2026-11-30, 브랜치 `feature/search-ai`)

같은 날 `feature/ingest-documents`(올리기·변환·색인·작업 표·문서 주소)가 따로 만들어지고 있어서,
그쪽 파일과 이름을 건드리지 않고 이 줄만의 포트와 PostgreSQL 어댑터(SQL 직접)를 두었다.

### 한 것

- 검색(FR20, FR21): `application/search/search_documents.py`, `adapters/outbound/postgres/search_index.py`,
  `GET /api/search`. 두 글자 묶음 GIN 후보 -> 묶음별 조각 수로 idf -> domain `keyword_score` 위 30개
  -> (Embedder가 있으면) pgvector 위 30개 중 코사인 0.40 이상 -> `fuse_and_group` -> 자료별 결과.
  휴지통 제외, `category_id`·`kind` 거르기(카테고리가 비어 있으면 "미분류"로 본다). 모델이 없거나 실패하면 `semantic_available: false`.
  일반 규칙 하나를 더했다: 키워드 조각은 1등 조각 점수의 35% 이상만 쓴다(흔한 묶음 하나만 겹친 조각들이 여러 조각 보너스로 정답을 밀어내는 일 방지).
- 채점(설계 §8.5): `backend/tests/eval/` 합성 자료 102건, 질문 20개, 두 글자 이하 검색어 5개, 참고용 바꿔 말한 질문 5개. `scripts/test.sh fr20`.
- Claude 호출(§6): `AiRunner` 포트, `adapters/outbound/claude/cli_runner.py`(명령 한 모양, 표준 입력, 허용 환경변수 4개, 호출마다 빈 폴더, 120/45초, schema/text_json, 사용량 읽기·어림, §6.4 분류, 토큰 가리기), `CommandRunner` 포트와 subprocess 구현. 가정 출력 저장본 `backend/tests/fixtures/claude/assumed_*`, S1 확인 스크립트 `scripts/s1_claude_probe.sh`.
- `analyze`(FR10, FR11, FR14, AI08): 앞 2만 자 + 제목 목록, 카테고리 목록과 설명, 무작위 표시로 감싼 자료, 묶음 밖 호출 -> FOR UPDATE로 다시 읽고 잠긴 칸 건너뛰기,
  새 카테고리(한 단계, `is_new`, 자리 번호, 저장 중심, 색 번호), 처음 별 자리, 버전, 작업 묶음·항목, 사용량, 변경 로그 `document.analyzed`(actor ai), 계수기, `reindex`(meta), `final_status`.
- `category_review`(FR17): 계수기 10에서 예약, 합치기·이름 고치기, 잠긴 자료는 옮기지 않음, 작업 묶음 하나, 별 자리 그대로(합쳐진 카테고리는 `merged_into_id`만).
- 답변(FR22): `POST /api/answers`(맨 앞 우선순위 100, worker 토큰이 없으면 503 `ai.unavailable`), `answer` 처리(본문 조각 6개만, 인용 검사, 없으면 found=false), `GET /api/jobs/{id}`.
- worker: AI 줄 처리기 3개, 예약 일 3개(토큰 상태 알리기와 `ai.no_token` 표시, 한도 대기 풀기, 점검 계수기). 처리기가 작업 상태를 스스로 적었을 때 줄 처리기가 건드리지 않도록 `JobStateRecorded` 신호.

### 확인한 것 (모두 컨테이너 안, `GA_LANE=ai`)

| 명령 | 결과 |
|---|---|
| `scripts/test.sh unit` | 339 passed |
| `scripts/test.sh integration` | 40 passed |
| `scripts/test.sh lint` | Contracts: 4 kept, 0 broken |
| `scripts/test.sh fr20` | 키워드만 hit@5 20/20, 짧은 검색어 5/5 (합성 자료라 낙관적. `backend/tests/eval/RESULTS.md`) |
| 이미지 안 `claude --help` | 쓰는 옵션이 모두 있음, `--effort`의 값에 `low`가 있음 |

### 확인하지 못한 것 / 남은 것

- **진짜 Claude 호출은 한 번도 하지 않았다**(토큰 없음). 출력 모양·오류 문구·사용량 칸·`--tools ""`와 `--json-schema`를 함께 쓸 때 `structured_output`이 오는지는 모두 가정이다. 토큰을 넣고 `scripts/s1_claude_probe.sh`를 돌린 뒤 `adapters/outbound/claude/output.py`와 저장본을 맞춘다.
- 뜻 검색은 가짜 숫자로만 확인했다. 진짜 Embedder가 붙은 뒤 기준값 0.40과 hit@5(뜻만, 합친 것)를 다시 잰다(S5).
- 두 작업 줄을 합친 뒤 연결할 것: `job_queue`의 claim이 `priority` 큰 것부터·`run_after`가 지난 것만 꺼내는지, `complete`가 `jobs.result`를 지우지 않는지, `embedder`의 모델 이름 칸, 문서 상태 흐름(`analyzing`으로 analyze를 넣는지).
- 문서 화면용 DocumentSummary 만들기가 이 줄(`adapters/inbound/http/search.py`)과 문서 주소 묶음에 따로 있다. 합친 뒤 하나로 정리한다.

## 단계 0. 뼈대 (2026-11-30)

### 한 것

- 폴더 구조(설계 §3.1): `backend/app/{domain,application,adapters,bootstrap}`, `backend/tests/{unit,integration}`, `backend/migrations`, `frontend/`.
- 이미지 하나(`Dockerfile`): 화면 빌드 -> Python 3.13 + Node 22 + Claude Code 2.1.229(npm 전역 설치, 버전 고정) + kordoc 4.25.34(npm 전역 설치). `api`와 `worker`가 같은 이미지.
- `docker-compose.yml`: `name: galaxy-archive`, 서비스 `db`(pgvector/pgvector:pg17)·`api`·`worker`, 볼륨 4개(db-data, originals, models, claude-home), api 포트는 `127.0.0.1`에만. 토큰은 worker에만. `.env`가 없어도 켜진다.
- 서버: `/api/health`와 빌드된 화면을 같은 주소에서 내준다. 요청 검사(찾아온 주소, 같은 출처, 전용 헤더 `X-Requested-With: galaxy-archive`)는 순수 판단(`domain/request_guard.py`) + 얇은 HTTP 어댑터.
- worker: 두 줄(ingest, ai) + 1분 예약 고리 + 빈 작업 처리기 등록부. API 키(`ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`)가 있으면 켜지지 않는다. 토큰이 없으면 "AI 일은 기다림"을 기록하고 계속 켜져 있다.
- 확장 지점: 라우터·작업 처리기·저장소·조립 각각 "파일 하나 + 목록에 한 줄"(README "개발" 참고).
- 데이터베이스: Alembic `0001`로 1단계 표 14개, GIN 색인(두 글자 묶음), `vector` 확장, 내용 지문 UNIQUE, `audit_log` UPDATE/DELETE/TRUNCATE 차단 트리거, "미분류" 카테고리 한 줄. 소유자 한 줄(`setup_pending`, `OWNER_LOGIN_ID` 기본 `owner`)은 api 시작 때 `cli migrate`가 보장한다.
- `import-linter`(`.importlinter`): 겹 규칙, domain 순수, application 포트만, 입구·출구 어댑터 독립.
- 화면: Vite + React + TypeScript + Tailwind v4, 테마 색은 CSS 변수(기본 어두운 테마), react-i18next(ko 기본, en 뼈대), `/api/health`를 부르는 작은 API 창구.
- `scripts/test.sh`(unit / integration / lint / frontend / all / build-test), README "실행"·"개발", `BUGFIX_LOG.md` 빈 양식.

### 확인한 것 (모두 컨테이너 안에서, 2026-11-30)

| 명령 | 결과 |
|---|---|
| `scripts/test.sh unit` | 62 passed |
| `scripts/test.sh integration` | 13 passed (진짜 db 컨테이너) |
| `scripts/test.sh lint` | Contracts: 4 kept, 0 broken |
| `scripts/test.sh frontend` | Test Files 2 passed, Tests 7 passed |
| `docker compose up -d --build` | db·api·worker 모두 healthy |
| `curl http://127.0.0.1:8000/api/health` | 200 `{"status":"ok","database":"up"}` |
| 다른 Host / 전용 헤더 없는 POST | 403 `request.bad_host` / `request.bad_origin` |
| 컨테이너 안 `claude --version`, `kordoc --version` | 2.1.229, 4.25.34 |
| API 키를 넣고 worker 실행 | `ForbiddenAiCredentials`로 시작 거절 |

### 남은 것 / 알아 둘 것

- 작업 표 어댑터(`JobQueue` 구현)와 변경 로그 쓰기, 올리기 등은 단계 1.
- kordoc 은 설치와 `--version`만 확인했다. 실제 HWP·HWPX 변환은 S2(실제 문서 필요)에서 확인한다.
- Claude 실제 호출은 하지 않았다(S1은 토큰 필요).
- 이미지가 크다(약 2GB). Claude Code 의 실행 파일이 대부분이다.
- 화면 테스트와 일부 서버 설정 테스트는 구현과 같은 커밋에 들어갔다(RED 커밋은 요청 검사·설정·worker에만 있다).
