<p align="center">
  <img src="docs/images/logo.png" width="88" alt="Galaxy Repo 로고">
</p>

<h1 align="center">Galaxy Repo</h1>

<p align="center"><b>끌어다 놓으면 AI가 정리하는 나만의 검색엔진</b></p>

<p align="center">
자료를 끌어다 놓기만 하면 AI가 요약·분류해 저장하고,<br>
문장으로 물으면 근거가 된 원문과 함께 찾아 주는 개인용 웹서비스입니다.<br>
내 컴퓨터의 Docker 컨테이너에서 돌고, AI는 <b>Claude 구독</b>으로 씁니다.
</p>

<p align="center">생성형 AI와 서비스개발 (3학년 2학기) · 기말 과제</p>

![전체 구조 3D 은하 화면](docs/images/galaxy-3d.jpg)

<p align="center"><sub>전체 구조(3D 은하) — 별 하나가 자료 하나, 색은 카테고리입니다. 실제 자료 1,229건을 넣고 "자율 지게차 논문"을 검색해 맞는 별에 고리가 생긴 모습입니다.</sub></p>

---

## 무엇을 하나요

노션처럼 사람이 직접 정리하지 않습니다. 넣기만 하면 AI가 정리하고, 나중에 문장으로 찾습니다.

### 기본 기능

| 기능 | 설명 |
|---|---|
| **자료 넣기** | PDF·HWP·Word·PowerPoint·Excel·Markdown·텍스트·코드·로그 파일을 끌어다 놓거나, 기사 URL·메모·논문 주소를 넣으면 검색할 수 있는 글로 바꿔 저장합니다. |
| **AI 자동 정리** | Claude 구독(`claude -p`)으로 요약과 핵심 단어를 만들고, 카테고리 안의 카테고리까지 여러 단계로 분류합니다. 분류한 이유도 한 줄 남깁니다. |
| **문장 검색** | 키워드 검색과 뜻 검색(임베딩)을 합쳐 찾습니다. 질문하면 AI가 답하고, 근거가 된 원문 위치를 함께 보여 줍니다. |
| **보기·고치기** | 변환된 글과 원본을 보고, 고치고, 다시 정리하고, 원본 파일을 내려받습니다. |
| **전체 구조 화면** | 모든 자료를 3D 은하(Three.js)와 2D 계층(원 안의 원)으로 한눈에 봅니다. 카테고리를 누르면 그 안으로 확대해 들어갑니다. |
| **Docker 실행** | `docker compose up` 한 번으로 데이터베이스·서버·작업자가 켜집니다. 이 컴퓨터(127.0.0.1)에서만 열립니다. |

### 새로 더한 기능 — Git의 장점과 팀 공유를 개인 저장소에

| 기능 | 설명 |
|---|---|
| **Yggdrasil Diff** | 모든 변경 이력을 빛나는 나무로 봅니다. 큰 가지는 맨 위 카테고리, 마디 하나가 변경 하나입니다. 바로 앞 모습과 줄 단위로 비교하고, 원하는 버전으로 되돌립니다. 저장은 git처럼 같은 내용은 한 번만, 압축해서, 달라진 부분만 합니다. |
| **AI 변경 묶음 · 휴지통** | AI가 한 번에 바꾼 분류를 버튼 하나로 통째로 되돌립니다. 지운 자료는 휴지통에 30일 동안 남습니다. 변경 로그에 누가·언제·무엇을 했는지 남습니다. |
| **폴더·git 이력 가져오기** | 이미 가진 폴더와 git 저장소를 원래 시각·커밋 메모 그대로 한 번에 옮깁니다. 이름과 날짜로 남은 여러 버전은 한 자료의 변경 이력으로 묶습니다. |
| **팀원 로그인과 토큰 한도** | 팀원은 가입을 요청하고 소유자가 승인해야 로그인합니다. 비밀번호를 여러 번 틀리면 잠기고, 팀원의 AI 사용량에는 하루 한도(기본 1명 15만·팀 합계 40만 토큰)가 있습니다. |
| **논문 주소 · 백업** | 논문 주소를 넣으면 공개된 PDF를 받아 저장합니다. 데이터베이스와 원본 파일을 한 파일로 백업하고 복원합니다. |

### 화면

| 홈 | 2D 계층 보기 |
|---|---|
| ![홈 화면](docs/images/home.jpg) | ![2D 계층 보기](docs/images/galaxy-2d.jpg) |
| **Yggdrasil Diff — 차이 보기** | **AI 변경 묶음** |
| ![Yggdrasil Diff 화면](docs/images/yggdrasil-diff.jpg) | ![AI 변경 묶음 화면](docs/images/ai-changes.jpg) |

---

## 실행하기

필요한 것은 [Docker Desktop](https://www.docker.com/products/docker-desktop/)과 Claude 구독(Pro 이상) 계정입니다.

1. Claude 로그인 토큰을 만듭니다. [Claude Code](https://docs.anthropic.com/en/docs/claude-code)를 설치하고(Node.js가 있으면 `npm install -g @anthropic-ai/claude-code`), 터미널에서 `claude setup-token`을 실행해 브라우저에서 로그인하면 토큰이 나옵니다.
2. `.env.example`을 복사해 `.env`를 만들고 `CLAUDE_CODE_OAUTH_TOKEN=` 뒤에 토큰을 붙여 넣습니다. `.env`는 Git에 올라가지 않습니다.
3. 이 폴더에서 켭니다. 처음에는 이미지를 만드느라 몇 분 걸립니다.

   ```bash
   docker compose up -d --build
   ```

4. 브라우저에서 <http://127.0.0.1:8000>을 엽니다.

- 처음 자료를 정리하거나 검색할 때 검색용 모델(약 750MB)을 한 번 내려받습니다. 첫 정리와 첫 검색이 오래 걸리는 것은 이 때문이며, 모델은 도커 볼륨(`models`)에 남아 다음부터는 바로 씁니다.
- 끄기: `docker compose down` (자료는 도커 볼륨에 남습니다). 자료까지 지우려면 `docker compose down -v`.
- 토큰이 없어도 켜지지만, 그때는 AI 정리가 시작되지 않고 기다리기만 합니다.
- 포트를 바꾸려면 `.env`에 `API_PUBLIC_PORT=8123`처럼 적습니다. 상태 확인 주소는 `/api/health`입니다.
- Windows의 Git Bash에서 `docker` 명령을 못 찾으면 `export PATH="/c/Program Files/Docker/Docker/resources/bin:$PATH"`를 먼저 실행합니다.
- 기본은 로그인 없이 혼자 쓰는 방식입니다. 팀원 로그인을 켜는 방법, 백업·복원, 폴더 가져오기는 [사용 안내](docs/USER_GUIDE.md)에 있습니다.

---

## 구조

```text
브라우저 ── http://127.0.0.1:8000
   │
   ▼
 api     FastAPI. 화면(React 빌드본)과 API를 함께 줍니다. 할 일은 작업 표에 넣습니다.
   │
 worker  작업 표에서 일을 꺼내 처리합니다.
   │      변환(PyMuPDF·kordoc·python-docx·trafilatura) → 요약·분류(claude -p, 구독 토큰)
   │      → 검색용 숫자 만들기(fastembed)
   ▼
 db      PostgreSQL 17 + pgvector. 자료의 글·변경 이력·작업 표·계정을 둡니다.
         원본 파일은 도커 볼륨(originals)에 따로 둡니다.
```

| 부분 | 쓴 것 |
|---|---|
| 서버 | Python 3.13, FastAPI, SQLAlchemy·Alembic, psycopg |
| 화면 | React 19, TypeScript, Vite, Tailwind CSS, Radix UI, three.js, i18next(한국어·영어) |
| AI | Claude Code CLI(`claude -p`)를 구독 토큰으로 실행, 검색용 임베딩은 fastembed |
| 데이터베이스 | PostgreSQL 17 + pgvector |
| 실행 | Docker Compose (db · api · worker) |

서버는 경량 헥사고날 구조입니다. `domain`은 바깥 라이브러리를 쓰지 않고, `application`은 포트만 쓰며, 프레임워크·데이터베이스·CLI는 `adapters`에만 둡니다. 이 규칙은 import-linter로 검사합니다.

```text
backend/    서버 (domain · application · adapters · bootstrap, 마이그레이션, 테스트)
frontend/   화면 (React)
scripts/    테스트 실행, 폴더·git 이력 가져오기 도구
docs/       기획·설계·기록 문서와 README 그림
samples/    시험용 실제 문서를 두는 자리 (내용은 Git에 올리지 않습니다)
CLAUDE.md   AI(Claude Code)가 이 저장소에서 지키는 작업 규칙
```

---

## 문서

| 문서 | 내용 |
|---|---|
| [사용 안내](docs/USER_GUIDE.md) | 팀원 로그인 켜기, Yggdrasil Diff, 폴더 가져오기, 백업과 복원, 논문 주소의 한계 |
| [개발 안내](docs/DEVELOPMENT.md) | 테스트 명령, 서버와 화면의 약속 시험, 기능을 더하는 방법 |
| [요구사항 (PRD·SRS)](docs/PRD_SRS.md) | 무엇을 만드는가. 과제 필수 기능, 새 기능, 결정 기록 |
| [구현 설계](docs/IMPLEMENTATION_DESIGN.md) | 어떻게 만드는가. 구조, 데이터, 작업 흐름, 테스트 |
| [구현 계획](docs/IMPLEMENTATION_PLAN.md) | 어떤 순서로 만들었고 어디까지 했는가 |
| [API 약속](docs/API_CONTRACT.md) | 서버와 화면이 주고받는 주소와 모양 |
| [Yggdrasil Diff 설계](docs/YGGDRASIL_DIFF.md) · [가져오기 설계](docs/IMPORT.md) | 기능별 설계 |
| [디자인 참고](docs/DESIGN_REFERENCE.md) | 화면 디자인 기준 |
| [사전 조사](docs/RESEARCH.md) | 만들기 전에 비슷한 서비스·기술·구독 규정을 조사한 보고서 |
| [개발 기록](docs/DEVELOPMENT_LOG.md) · [버그 기록](docs/BUGFIX_LOG.md) | 단계마다 한 것·확인한 것, 버그마다 증상·원인·수정·검증 |
| [소유자 질문](docs/OWNER_QUESTIONS.md) | AI가 만들면서 묻고 정한 것 |

---

## 어떻게 만들었나

Claude Code로 바이브 코딩했습니다. 사람은 무엇을 만들지 정하고 결과를 확인했고, AI는 [CLAUDE.md](CLAUDE.md)의 규칙에 따라 요구사항 → 설계 → 계획 → 테스트 먼저(TDD) 구현 순서로 만들었습니다.

- **기간**: 2026년 11월 30일 ~ 12월 1일 (12월 2일 발표·시연)
- **커밋 403개**: 기능 119 · 테스트 89 · 버그 수정 60 · 기능 브랜치 merge 44. 테스트를 먼저 넣은 커밋은 제목 끝에 `(RED)`를 붙였습니다(64개).
- **기능마다 브랜치**에서 만들고 main에 merge했습니다. 버그 수정 커밋 본문에는 증상·원인·수정·검증을 적었습니다.
- **테스트**: 서버 테스트 함수 1,232개, 화면 테스트 482개 (코드에서 센 수). 실제 Claude 대신 저장해 둔 출력으로 돌려 구독 사용량을 쓰지 않습니다.

## 한계와 다음 할 일

- 개인용 서비스입니다. 이 컴퓨터(127.0.0.1)에서만 열리고, 팀원도 같은 컴퓨터에서 계정을 바꿔 쓰는 것을 전제로 했습니다.
- 저장한 자료와 비슷한 논문·기사를 찾아 원문까지 확인해 추천하는 기능은 다음에 만들 기능입니다.
- 자료가 들어온 순서대로 은하가 자라는 타임랩스는 `feat/galaxy-timelapse` 브랜치에 있고, 아직 main에 합치지 않았습니다.
- PDF 변환에 쓰는 PyMuPDF는 AGPL 라이선스입니다.
