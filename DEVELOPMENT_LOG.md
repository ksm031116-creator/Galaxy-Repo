# 개발 기록

단계가 끝날 때마다 한 것, 확인한 것, 남은 것을 적는다. 새 기록은 위에 쌓는다.

## 단계 1 (자료 넣기·문서 레인) — `feature/ingest-documents` (2026-11-30)

### 한 것

- 작업 줄(`jobs` 표): 줄별 `FOR UPDATE SKIP LOCKED` 꺼내기(우선순위 → 먼저 들어온 순), 꺼낼 때 횟수 +1(3 초과는 실행 없이 failed), 변환 줄 실패 재시도(30초·120초 뒤, 세 번째는 포기), `waiting_quota` 대기(횟수에 안 셈), 켜질 때 자기 이름의 `running` 되살리기, 하루 한 번 `purge`.
- 올리기: 파일(`files` 필드, 임시 파일로 받으며 SHA-256, 100MB, 중복·휴지통 판별, 지문 이름으로 저장), 기사 주소, 메모. 자료 줄·변경 로그·첫 작업을 한 묶음으로 만든다.
- 변환(자식 프로그램, 60초, 1GB, 압축 폭탄 검사): PDF, DOCX, MD/TXT(UTF-8→CP949), HWPX/HWP(kordoc, HWPX는 작은 XML 리더로 되돌림). 지원하지 않는 형식과 변환 실패는 `convert_failed` + 이유 코드, 파일 이름으로 찾을 수 있다.
- 기사 가져오기(trafilatura + 주소 검사, 넘겨주기 직접 3번), 조각내기·색인(메타 조각 ord 0, 두 글자 묶음, 임베딩, 지우고 다시 넣기), `reindex`(all/meta), 색인 뒤 `analyze` 넣기(토큰 없으면 `waiting_ai` + `ai.no_token`).
- 자료 API(목록·보기·수정·삭제·재시도·재정리·원본), 카테고리·별·상태 읽기, `purge` 작업.

### 확인한 것 (컨테이너 안, `GA_LANE=ingest`)

| 명령 | 결과 |
|---|---|
| `scripts/test.sh unit` | 276 passed |
| `scripts/test.sh lint` | Contracts: 4 kept, 0 broken |
| `scripts/test.sh integration` | 68 passed (진짜 db 컨테이너, 변환기·kordoc 포함) |

### 관찰 S3 (변환)

- PDF: `pymupdf4llm` 2.x는 기본으로 레이아웃 분석(onnxruntime)을 켜서 1GB 제한 안에서 뜨지 않고 느리다. `use_layout(False)`로 끄면 한 쪽짜리 한국어 PDF가 약 0.2초(`BUGFIX_LOG.md`). 글자가 20자 미만이면 `convert.scanned`(글자 없음)로 표시하고 파일 이름만 색인한다.
- HWPX: 직접 만든 HWPX(문단 2개와 표 1개)를 kordoc이 약 1.8초에 문단·표(마크다운 표)로 정확히 변환했다. kordoc이 없을 때는 작은 XML 리더가 같은 글을 꺼낸다(표 칸 글자가 중복되지 않음).
- HWP 5.x: **실제 HWP 5.x 파일로는 확인하지 못했다.** 열 수 없는 가짜 OLE 파일을 주면 kordoc이 실패하고 `convert.hwp_failed`로 끝나며 파일 이름 검색은 된다는 것까지만 확인했다.
- DOCX는 `markitdown` 대신 `python-docx`로 제목·목록·표를 마크다운으로 만든다(의존 패키지를 줄이려고).
- 압축 폭탄: 풀면 210MB가 되는 DOCX는 풀기 전에 `convert.archive_too_large`로 거절한다. 시간 제한과 메모리 제한은 자식 프로그램을 죽이는 것으로 확인했다.

### 관찰 S4 (임베딩 모델, 16코어 개발 컴퓨터의 컨테이너)

- 모델 `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`(fastembed), 숫자 384개.
- 처음 쓸 때 내려받기+읽기 26초, 캐시(models 폴더) 약 756MB(onnx 여러 파일), 캐시에서 다시 읽기 약 3초.
- 메모리: 모델 둘을 연이어 읽은 프로세스의 최대 상주 메모리가 약 1.2GB, 200개 조각 처리 뒤 약 1.3GB(모델 하나는 대략 0.6~0.7GB로 추정).
- 속도: 평균 155자 조각 200개를 20초에 처리, 초당 약 10개. 자료 하나(조각 수십 개)는 몇 초, 100건 이상을 한꺼번에 올리면 분 단위가 걸린다.
- 모델은 한 번에 128토큰까지만 읽는다고 알려져 있어 300자 조각의 뒷부분은 뜻 검색에서 잘릴 수 있다(설계 §8.1-5에서 예고한 문제). 조각 크기 조정은 S5에서 한다.
- 진짜 모델로 올리기→색인 흐름(`test_ingest_e2e.py`의 두 시험)을 한 번 돌려 통과했다.

### 남은 것 / 알아 둘 것

- AI 줄(`analyze`·`answer`·`category_review`)과 검색, 카테고리 만들기, 별 자리 정하기, `POST /api/galaxy/relayout`은 다른 레인이다. 이 레인은 `analyze` 작업을 AI 줄에 넣기만 한다.
- 변환 줄 작업이 마지막 시도에서도 예상 밖 오류로 실패하면 자료를 `convert_failed` + `convert.error`로 둔다.
- 올리기는 starlette가 다중 파트를 임시 파일로 먼저 받으므로 100MB 한도는 그 뒤에 읽으면서 확인한다.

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
