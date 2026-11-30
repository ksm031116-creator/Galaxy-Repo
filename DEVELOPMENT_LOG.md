# 개발 기록

단계가 끝날 때마다 한 것, 확인한 것, 남은 것을 적는다. 새 기록은 위에 쌓는다.

## 은하 화면 (단계 8·10, 브랜치 feature/galaxy-view, 2026-11-30)

### 한 것

- `frontend/src/galaxy/` 아래에 은하 화면 전부. `core/`는 three.js 와 DOM 을 쓰지 않는 계산(팔레트·최신성 밝기, 별 버퍼, 호버·검색·범례 강조, 카메라 맞춤, 화면 좌표와 가까운 별 고르기, 줌 단계별 이름표, 범례, 프레임 통계, 주소 인자, 결정적인 가짜 자료). `three/`는 `THREE.Points` 하나로 모든 별을 그리는 엔진, `ui/`와 `GalaxyPage.tsx`는 React 껍데기.
- 별 위치는 서버 값을 그대로 복사한다(클라이언트 배치 없음). 다시 받아 와도 카메라와 별이 움직이지 않는다. "다시 배치"는 확인 뒤 `POST /api/galaxy/relayout`, 작업이 끝나면 다시 받고 전체 화면으로 맞춘다.
- 검색: 입력창과 `?q=`. `GET /api/search` 결과 문서의 별만 밝히고(크기 1.4배, 흰 링) 나머지는 25%. Enter 나 `?q=` 로 열면 일치한 별이 다 보이게 카메라를 맞춘다.
- `?demo=1000`, `?demo=5000`: 서버 없이 가짜 별로 돌고 초당 프레임 측정판(지금, 30초 평균, 최저, NFR04 기준 충족 여부, 그래픽 이름)을 보인다.
- WebGL 이 없으면 항목 목록 보기로 바꾼다(키보드·스크린 리더용 대체 보기로도 쓴다). 움직임 줄이기 설정이면 맥박·감쇠·카메라 이동 애니메이션을 끈다. 빛 번짐은 기본 꺼짐, 켤 때만 불러온다.

### 확인한 것 (컨테이너, 2026-11-30)

| 명령 | 결과 |
|---|---|
| `GA_LANE=galaxy scripts/test.sh frontend` | Test Files 11 passed, Tests 77 passed |
| 컨테이너 안 `npm run build` (tsc + vite build) | 통과. three 엔진은 별도 조각(557kB), 빛 번짐은 더 별도 조각(16kB) |
| 빌드한 화면을 컨테이너에서 띄워 앱 안 브라우저로 열기 | 1,000개 평균 약 60fps, 5,000개 평균 약 56~60fps(Intel Iris Xe, 이 브라우저의 화면 주사율 한도 안). 별 고르기·검색·패널·문서 열기 버튼 동작을 눈으로 확인 |

### 남은 것 / 알아 둘 것

- 30초 평균 측정과 NFR04 기록은 소유자 노트북의 평소 브라우저에서 `/galaxy?demo=5000`을 30초 열어 측정판의 평균을 README 에 적는다. 위 수치는 화면 주사율(약 60Hz) 한도에 걸려 있어 여유를 말해 주지는 않는다.
- 실제 서버가 없어서 `GET /api/galaxy`, `/api/search`, `/api/documents/{id}`, `/api/jobs/{id}` 와의 연결은 계약 문서 기준으로만 만들었다(합칠 때 확인).
- `color_index` 는 0부터 시작하는 것으로 정했다(10 이상이면 돌려 씀). 서버가 1부터 주면 맞춰야 한다.
- 관련 항목 선, 별 사이 이동(Tab), 편집 버튼, 2D 보기는 만들지 않았다(이번 범위 밖).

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

## 단계 11~13 화면: 카테고리, 계정, 변경 로그, 휴지통 (frontend-step2 작업, 2026-11-30)

### 한 것

- 카테고리(`/categories`): `GET /api/categories` 를 `parent_id` 로 4단계 나무로 만들고, 노드마다 색·이름·바로 든 자료 수·하위 포함 합계·"새로 생김" 배지, "미분류" 노드(맨 뒤)를 보여 준다. 노드를 고르면 `GET /api/documents?category_id=` 로 자료를 나열하고 `마케팅 > 브랜드 > 사례` 경로를 적는다. 나무는 화살표 키·Home·End·Enter 로 조작한다. 홈 목록과 검색 결과에도 같은 경로 글자를 넣었고, 자료 보기의 경로 조각은 이 화면으로 이어진다.
- 계정: 최초 설정, 로그인, 가입 요청, 승인 대기 화면과 로그아웃. 모두 `GET /api/session` 으로 정해진다. 주소를 그대로 두고 화면만 바꿔서 로그인 뒤 원래 가려던 화면이 열린다. 한 명이 쓰는 모드는 달라진 것이 없다.
- 팀 관리(`/team`): 소유자만. 가입 요청 승인·거절, 계정 상태 배지. 팀원에게는 메뉴가 안 보이고 직접 열면 안내가 나온다.
- 변경 로그(`/history`): 최근 순, 사람·AI·시스템 표시, 요청한 사람, 행동 문구, 필터 3개, 더 보기. 읽기만 된다.
- 휴지통(`/trash`): 남은 날수, 복원(복원한 자료로 가는 링크가 있는 토스트), 소유자 전용 완전 삭제(확인 대화상자). 자료 보기에서 지우면 토스트에 "되돌리기"가 나온다.
- 가짜 서버: 계정 상태 4가지, 로그인 실패 5회 잠금, 가입 요청 5회 제한, 소유자 전용 403, 자기 행동을 변경 로그로 남김, 휴지통 30일 보존.

### 확인한 것

컨테이너 안에서 `GA_LANE=fe2 scripts/test.sh frontend`, `npx tsc --noEmit`, `npm run build` 를 돌렸다. 결과 숫자는 작업 보고에 적었다.

### 남은 것 / 알아 둘 것

- 진짜 서버와는 연결해 보지 못했다. 계약과 같은 모양의 가짜 서버로만 시험했다.
- 변경 로그의 날짜별 묶음 머리글, 카테고리 이름 바꾸기·이동·병합·삭제, 휴지통 "비우기"는 이번 범위(FR 목록)에 없어 넣지 않았다.
- 로그인 중에 세션이 끊겨 401 이 오는 경우의 자동 처리는 하지 않았다(화면을 새로 고치면 로그인 화면이 나온다).
- 전체 시험을 기본 병렬로 돌리면 느린 컴퓨터에서 `edit.test.tsx` 가 시간 초과로 흔들린 적이 있다(단독 실행은 통과). 동시 실행 수를 4로 제한(`vite.config.ts` 의 `maxWorkers`)하자 모두 통과했다.
