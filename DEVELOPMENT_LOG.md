# 개발 기록

단계가 끝날 때마다 한 것, 확인한 것, 남은 것을 적는다. 새 기록은 위에 쌓는다.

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

## 단계 7. 화면 (frontend-screens 작업, 2026-11-30)

### 한 것

- 디자인 시스템: `docs/DESIGN_REFERENCE.md` 3장의 토큰을 `frontend/src/styles/tokens.css`에 그대로 옮기고 Tailwind 이름에 연결했다. Pretendard와 Geist Mono는 npm 패키지로 묶어 오프라인에서도 보인다. shadcn/ui 방식 부품(Radix + cva + tailwind-merge)을 `src/components/ui/`에 두었다(버튼, 입력, 대화상자, 확인 대화상자, 탭, 툴팁, 스켈레톤, 카드, 토스트, 명령 팔레트).
- 전체 틀: 사이드바, 위쪽 바, `GET /api/status`로 움직이는 안내 띠("AI 정리가 대기 중입니다: …"), `GET /api/session`을 보는 세션 확인(한 명이 쓰는 모드에서는 바로 사용, 계정 모드에서 로그인이 필요하면 안내 화면), Ctrl+K 명령 팔레트, 단축키(`/`, `G` 다음 `H/S/G`, `N`, `U`).
- 화면: 홈(SC03), 검색 결과(SC04, AI 답변 카드 포함), 자료 보기(SC05), 편집(SC06). "전체 구조" 메뉴는 `/galaxy`로 이어지고, 은하 화면이 합쳐지기 전까지는 "준비 중" 화면이 나온다.
- `src/shared/api/`: 계약을 그대로 옮긴 형식(`types.ts`), 진짜 호출(`http.ts`, 모든 요청에 `X-Requested-With: galaxy-archive`), 메모리 속 가짜 서버(`fake.ts`), 오류 코드 → 문구 표(`errors.ts`), 상태 확인 훅(`shared/hooks.ts`).
- 서버 없이 화면 보기: `VITE_FAKE_API=1 npm run dev` (가짜 서버와 예시 자료로 뜬다).

### 확인한 것 (컨테이너 안, 2026-11-30)

| 명령 | 결과 |
|---|---|
| `GA_LANE=fe scripts/test.sh frontend` | Test Files 8 passed, Tests 60 passed |
| `npx tsc --noEmit` | 오류 없음 |
| `npm run build` | 성공, `dist/assets`에 Pretendard woff2 98개가 들어감 |
| 브라우저(가짜 서버 + vite 개발 서버) | 홈, 검색 결과, 자료 보기가 보이는 것을 눈으로 확인. 그 밖의 화면과 끌어다 놓기는 시험 코드로만 확인 |

### 남은 것 / 알아 둘 것

- 진짜 서버와의 연결은 서버가 없어 확인하지 못했다. 계약과 같은 모양의 가짜 서버로만 시험했다.
- 카테고리 색 번호(`color_index`)는 0부터 시작한다고 보고 10으로 나눈 나머지를 팔레트에 쓴다.
- 홈의 카테고리 카드에 "최근 항목 3개 제목"은 넣지 않았다(카테고리마다 요청이 더 필요해서).
- 오른쪽 "관련 항목", 원본 PDF 미리보기, 팀 관리, 설정, 단축키 도움말(`?`)은 이번 범위에 넣지 않았다.
