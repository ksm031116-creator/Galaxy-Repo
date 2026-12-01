# Galaxy Repo

자료를 끌어다 놓으면 AI가 요약·분류해 저장하고, 문장으로 물으면 원문과 함께 찾아 주는 개인용 웹서비스입니다.
내 컴퓨터의 도커 컨테이너에서 돌아갑니다. (지금은 뼈대 단계라 빈 화면과 상태 확인만 됩니다.)

## 실행

필요한 것: Docker Desktop. 명령은 Git Bash에서 이 폴더로 들어가 실행합니다.

```bash
export PATH="/c/Program Files/Docker/Docker/resources/bin:$PATH" MSYS_NO_PATHCONV=1
docker compose up -d --build     # 켜기 (처음에는 이미지를 만드느라 몇 분 걸립니다)
```

- 브라우저에서 <http://127.0.0.1:8000> 을 엽니다. 이 컴퓨터에서만 열립니다.
- "서버가 정상으로 켜져 있습니다"가 보이면 됩니다. 상태 확인 주소는 `http://127.0.0.1:8000/api/health` 입니다.
- 끄기: `docker compose down` (자료는 도커 볼륨에 남습니다). 자료까지 지우려면 `docker compose down -v`.
- 포트를 바꾸려면 `.env`에 `API_PUBLIC_PORT=8123` 처럼 적습니다.
- `.env` 파일이 없어도 켜집니다. 다만 Claude 로그인 토큰(`CLAUDE_CODE_OAUTH_TOKEN`)이 없으면 AI 일은 기다리기만 합니다. `.env.example`을 복사해 `.env`로 만들고 토큰을 채우세요. `.env`는 Git에 올라가지 않습니다.
- 처음에 정한 소유자 ID(`OWNER_LOGIN_ID`, 기본 `owner`)는 나중에 바꿀 수 없습니다.

## 로그인 모드와 처음 설정 (계정 기능)

기본은 `single_owner`(로그인 없이 바로 씀)입니다. 팀으로 쓰려면 `.env`에 `GA_AUTH_MODE=accounts`를 적고 `docker compose up -d --build`로 다시 켭니다.

1. 처음 켜면 api가 한 번만 쓰는 설정 코드를 만들어 기록(로그)에 한 줄 찍습니다. 이 컴퓨터에서 읽습니다: `docker compose logs api | grep "setup code"`. 데이터베이스에는 코드의 지문만 저장되고 코드는 다시 보여 주지 않습니다. 설정이 끝나기 전에 api를 다시 켜면 새 코드가 나오고 앞의 코드는 못 씁니다.
2. 설정 화면에 코드와 비밀번호(8자 이상)를 넣으면 소유자 계정(ID는 `OWNER_LOGIN_ID`)이 완성되고 로그인됩니다. 코드는 한 번만 쓸 수 있습니다.
3. 팀원은 가입을 요청하고, 소유자가 팀 관리에서 승인하면 로그인할 수 있습니다. 팀원은 연속 5번 틀리면 5분간 잠기고, 소유자는 틀릴 때마다 최대 30초까지 기다리게 됩니다.
4. 다시 `single_owner`로 돌리면 로그인 없이 쓰는 방식으로 돌아갑니다(계정 줄은 남습니다).

## 개발

빌드와 테스트는 모두 컨테이너 안에서 돌립니다. 이 폴더에 `node_modules`나 `.venv`를 만들지 않습니다(OneDrive 동기화 문제). 테스트는 소스 폴더를 읽기 전용으로 연결해 돌리므로 코드를 고친 뒤 이미지를 다시 만들 필요가 없습니다.

```bash
export PATH="/c/Program Files/Docker/Docker/resources/bin:$PATH" MSYS_NO_PATHCONV=1
scripts/test.sh unit          # 서버 단위 테스트 (데이터베이스 필요 없음)
scripts/test.sh integration   # 서버 통합 테스트 (db 컨테이너를 켜고, 시험용 데이터베이스를 만들었다 지움)
scripts/test.sh lint          # 폴더 의존 방향 검사 (import-linter, 설정은 .importlinter)
scripts/test.sh frontend      # 화면 테스트 (vitest)
scripts/test.sh fr20          # 검색 품질 채점: 합성 자료 102건에 질문 20개, hit@5 (결과는 backend/tests/eval/RESULTS.md)
scripts/test.sh record-fixtures  # 서버가 실제로 주는 응답을 frontend/tests/fixtures/server/*.json 에 다시 기록 (아래 "서버와 화면의 약속 시험")
scripts/s1_claude_probe.sh    # (토큰을 넣은 뒤 한 번) 진짜 Claude 출력 모양을 backend/tests/fixtures/claude/s1_*.json 에 저장
scripts/test.sh all           # 위 넷을 차례로
scripts/test.sh build-test    # requirements.txt / package.json 이 바뀐 뒤 테스트용 이미지를 다시 만들 때
```

화면 테스트는 진짜 서버 없이, 계약을 그대로 따르는 메모리 속 가짜 서버(`frontend/src/shared/api/fake.ts`)로 돕니다. 서버 없이 화면만 둘러보려면 `frontend/`를 컨테이너 안에서 `VITE_FAKE_API=1 npm run dev` 로 띄웁니다.

### 서버와 화면의 약속 시험 (계약 시험)

서버와 화면이 따로 만들어져도 어긋나지 않게 두 시험이 같은 파일을 나눠 씁니다.

- `backend/tests/integration/test_contract_fixtures.py`: 진짜 FastAPI 앱 + PostgreSQL + 가짜 Embedder + 대본대로 답하는 가짜 `claude`로 올리기 → 정리 → 검색 → 편집 → 버전 → 휴지통 → 변경 묶음 → 논문 → 다시 배치 → 계정(가입·승인·권한·로그인 지연)까지 한 순서로 돌고 엔드포인트마다 응답을 `frontend/tests/fixtures/server/*.json`으로 남깁니다. 평소(`scripts/test.sh integration`)에는 파일을 쓰지 않고, **지금 서버의 응답 모양(키와 값의 종류)이 커밋된 파일과 같은지** 견줍니다. 서버가 응답을 몰래 바꾸면 여기서 실패합니다.
- `frontend/tests/server-fixtures.test.tsx`: 같은 파일을 진짜 클라이언트(`httpApi`)와 주요 화면(홈, 검색, 자료 보기와 버전·논문, 카테고리, 은하, 변경 이력, 휴지통, 팀, AI 변경 묶음)에 먹여, 화면 형식(`types.ts`)과 문구가 서버 응답과 맞는지 봅니다.

서버 응답을 일부러 바꾼 뒤에는 `docs/API_CONTRACT.md`와 화면을 고치고 파일을 다시 만듭니다.

```bash
scripts/test.sh record-fixtures   # db 컨테이너를 켜고 위 순서를 돌아 frontend/tests/fixtures/server/*.json 을 덮어쓴다
git diff frontend/tests/fixtures  # 무엇이 바뀌었는지 확인하고 커밋한다 (날짜는 고정값, 번호는 새 데이터베이스 기준이라 같게 나온다)
scripts/test.sh frontend          # 화면 시험이 새 파일로도 통과하는지
```

처음 한 번은 테스트용 이미지를 만드느라 몇 분 걸립니다. 전체 서비스는 `docker compose up -d --build`로 켭니다.

### 기능을 더하는 방법 (공유 파일을 고치지 않고 한 줄만 더합니다)

| 더할 것 | 새 파일 | 한 줄 더할 곳 |
|---|---|---|
| HTTP 주소 묶음 | `backend/app/adapters/inbound/http/<기능>.py` (`build_router(container)` 가 `APIRouter` 반환) | `adapters/inbound/http/registry.py` 의 `ROUTER_MODULES` |
| 작업 처리기 | `backend/app/adapters/inbound/worker/<기능>_jobs.py` (`register(registry, container)` 에서 `registry.handler(종류, "ingest"/"ai", 함수)`, 예약 일은 `registry.schedule(이름, 함수)`) | `adapters/inbound/worker/registry.py` 의 `HANDLER_MODULES` |
| 저장소 | `backend/app/adapters/outbound/postgres/<이름>.py` (연결을 받아 저장소를 돌려주는 클래스) | `adapters/outbound/postgres/repositories.py` 의 `REPOSITORY_FACTORIES` (`"documents": PgDocumentRepository`). 쓸 때는 `with uow: uow.documents` |
| 조립 | `backend/app/bootstrap/features/<기능>.py` (`wire(container)`; `container.provide("이름", 객체)`) | `bootstrap/feature_registry.py` 의 `FEATURE_MODULES` |
| 표 | `backend/migrations/versions/` 에 새 순서 파일 (`down_revision` 은 직전 것) | 없음 |

작업 줄의 진짜 구현(작업 표)을 붙이려면 `JobQueue` 포트(`application/ports/jobs.py`)를 구현해 `container.provide("job_queue", ...)` 합니다.

### 폴더 규칙

`domain`은 바깥 라이브러리를 쓰지 않고, `application`은 포트만 쓰고, 프레임워크·데이터베이스는 `adapters`에만 둡니다. 조립은 `bootstrap` 한 곳입니다. `scripts/test.sh lint` 가 이를 검사합니다.

### 자료 넣기 쪽 알아 둘 것

- `GA_EMBEDDER=fake`를 주면 검색용 모델 대신 가짜 숫자를 쓴다(시험용). 기본은 fastembed이고 모델 파일은 `models` 볼륨에 처음 쓸 때 한 번 내려받는다(약 750MB).
- `GA_TEST_MODELS_DIR=/models`를 주고 `tests/integration/test_ingest_e2e.py`를 돌리면 진짜 모델로 한 번 확인한다(수동).
- `WORKER_NAME`(기본 `worker`)은 작업 표의 `locked_by` 이름이다. 켜질 때 이 이름으로 `running`인 작업을 되살린다.
- HWP 5.x는 kordoc에 맡기고, 실패하면 "변환 실패" + 파일 이름 검색으로 둔다. 직접 만든 HWPX에서만 변환을 확인했다.
- `.pptx`·`.xlsx`는 새 라이브러리 없이 ZIP 안의 글이 든 XML만 읽어 변환한다(영상이 든 큰 발표 자료도 메모리에 통째로 올리지 않는다). 파일 하나의 올리기 한도는 200MB다.
- PyMuPDF는 AGPL 라이선스다(개인용 과제에는 문제가 없다). 걸리면 `pypdf`로 바꿀 수 있다.

## 백업과 복원

- `POST /api/admin/backups` 로 백업을 만들면 worker 가 `backups` 볼륨에 `backup-YYYYMMDD-HHMM.tar.gz` 하나를 만듭니다. 안에는 데이터베이스 내보내기(`db.pgdump`)와 원본 파일만 들어 있고, `.env`·Claude 토큰·모델 파일·claude-home 은 들어가지 않습니다. 목록은 `GET /api/admin/backups`.
- 폴더로 보관하려면 `.env`에 `BACKUP_DIR=C:/백업폴더` 처럼 적습니다(기본은 도커 볼륨 `backups`).
- **복원은 명령으로만 합니다.** 백업 뒤에 생긴 자료·계정·변경 로그는 모두 사라집니다.

```bash
docker compose stop worker
docker compose exec api python -m app.adapters.inbound.cli restore backup-20261201-0130.tar.gz
docker compose start worker
```

경고가 나오고 `restore` 를 입력해야 진행합니다(`--yes` 로 생략). 데이터베이스는 한 번에 되돌려지므로 중간에 실패하면 바뀌지 않습니다. 복원한 사실은 변경 로그에 남습니다.

## 논문 주소 넣기의 한계

- 무료로 공개된 PDF(arXiv, OpenAlex·Semantic Scholar 가 알려 주는 공개 위치)만 받습니다. 공개본이 없으면 제목·저자·초록·링크만 저장하고 "PDF를 직접 올려 주세요"라고 안내합니다. 로그인·결제 장벽을 넘거나 미러 사이트를 쓰는 일은 하지 않습니다.
- 학교 도서관 등으로 받은 유료 논문은 직접 올리되, 팀원이 내려받을 수 있으므로 남에게 나눠 주면 안 되는 파일은 올리지 않습니다.
- 조회 서비스에는 이메일이나 계정 이름을 보내지 않습니다. arXiv 는 3초에 한 번만 부릅니다.

## Yggdrasil Diff (파일 변경 이력)

자료가 바뀐 이력을 git처럼 보고, 빛나는 나무로 한눈에 보는 탭입니다. 왼쪽 메뉴의 "Yggdrasil Diff" 또는 <http://127.0.0.1:8000/yggdrasil> 로 엽니다.

- **첫 화면(나무 한 그루)**: 줄기 = 보관함, 큰 가지 = 맨 위 카테고리, 빛나는 구슬 = 바로 아래 카테고리입니다. 변경이 많은 가지일수록 굵고 구슬이 크며, 이름표에 변경 수가 붙습니다. 이 화면에는 실제 변경을 그리지 않습니다.
- **가지 확대**: 가지나 구슬을 누르면 새 나무가 아니라 **누른 그 가지가 같은 색·같은 방향으로 확대**되어 화면 구석에서 들어옵니다(줄기·뿌리·바닥 없음). 그 가지에 아래 카테고리가 곁가지로 달리고, 곁가지를 누르면 다시 그 가지가 확대됩니다. 더 들어갈 곳이 있는 곁가지는 구슬로, 마지막 단계 곁가지는 변경(마디)을 달고 나옵니다. 자료 하나 = 잔가지, 빛나는 마디 = 변경 하나(가지 끝이 최신). 사람이 한 변경은 흰 원, AI가 한 변경은 보랏빛 마름모, 되돌리기는 호박빛 고리입니다. 위쪽 길 표시나 브라우저 뒤로 가기로 앞 화면에 돌아갑니다.
- **변경 목록과 차이 보기**: 마디나 목록의 한 줄을 고르면 누가 언제 무엇을 바꿨는지와, 바로 앞 모습과의 차이가 줄 단위(`−` 지워짐, `+` 더해짐)로 보입니다. 한 줄 보기와 나란히 보기를 고를 수 있습니다.
- **새 버전 올리기**: 자료 보기의 "새 버전 올리기"로 고친 파일을 올리면 새 자료가 아니라 같은 자료의 다음 변경이 됩니다. 지금 내용과 완전히 같은 파일은 받지 않습니다.
- **코드 파일**: `.py .js .ts .java .json .yaml` 등 코드·설정 파일을 그대로 받습니다. 차이 보기의 줄 번호는 실제 파일의 줄 번호와 같습니다.
- **이 버전으로 되돌리기**: 고른 변경 **직후의 전체 모습**(제목·요약·분류·본문·원본 파일)으로 돌아갑니다. 되돌리기도 새 변경으로 남으므로 다시 돌아올 수 있습니다. 변경마다 그 시점의 원본 파일을 내려받을 수 있습니다.
- **용량**: git처럼 내용 지문으로 저장하고(같은 내용은 한 번만), 압축하고, 앞 버전과 달라진 부분만 저장합니다. 얼마나 아꼈는지는 나무 화면의 "저장 공간" 카드에 나옵니다.
- 자료가 많을 때의 모습은 `http://127.0.0.1:8000/yggdrasil?demo=200` 으로 미리 볼 수 있습니다(가짜 자료, 저장되지 않음).
- 곁가지에 함께 다는 변경은 작게 그립니다(가지당 자료 12개, 자료마다 최근 변경 12개까지). 마지막 단계 카테고리를 고르면 크게, 변경이 많은 자료 80개까지 그립니다(더 있으면 위에 안내가 뜹니다). 고른 카테고리는 주소(`?category=`)에 남고, 변경 목록의 "카테고리"를 골라도 같습니다.
- 규모 시험(자료 1,250개·변경 2,700개, 몇 분 걸림): `docker run` 으로 통합 시험을 돌릴 때 `-e GA_SCALE_TEST=1` 을 붙여 `tests/integration/test_yggdrasil_scale_pg.py -s` 를 돌리면 요청마다 잰 시간을 출력합니다. 평소 `scripts/test.sh integration` 은 자료 60개·변경 300개로 같은 길을 지납니다.

설계는 `docs/YGGDRASIL_DIFF.md`, 요청 모양은 `docs/API_CONTRACT.md`의 "Yggdrasil Diff" 절에 있습니다.

## 폴더의 자료를 한꺼번에 넣기 (가져오기 도구)

이미 가지고 있는 폴더의 문서·논문·코드·발표 자료를 한 번에 넣고, 이름과 날짜로 남은 여러 버전을 한 자료의 변경 이력으로 가져옵니다. 설계는 `docs/IMPORT.md`에 있습니다.

1. 가져오기 목록(JSON)을 만듭니다. 실제 경로가 들어가므로 **저장소 밖**에 둡니다.

   ```json
   {
     "base": "C:/내 폴더",
     "items": [
       { "path": "문서/계획.md" },
       { "title": "control.py", "versions": [ { "path": "코드/control_ORIG.py" }, { "path": "코드/control_fix1.py" }, { "path": "코드/control_fix2.py" } ] }
     ]
   }
   ```

   - `path`만 있으면 파일 하나, `versions`가 있으면 버전 사슬(앞이 오래된 것)입니다. 사슬은 자료 하나가 되고 버전마다 변경 하나가 생깁니다.
   - 변경의 시각은 파일을 고친 시각, 메모는 폴더와 파일 이름입니다. 항목에 `"authored_at"`(시간대가 붙은 ISO 8601)과 `"note"`를 적어 바꿀 수 있습니다.

2. 서버가 켜진 상태에서 돌립니다(단일 소유자 모드).

   ```bash
   py -X utf8 scripts/import_folder.py 목록.json --dry-run   # 무엇을 올릴지만 본다
   py -X utf8 scripts/import_folder.py 목록.json             # 올린다
   ```

   - 사슬의 중간 버전은 AI가 정리하지 않고 마지막 버전만 정리합니다(구독 사용량을 아낍니다).
   - 끝난 항목은 목록 옆의 상태 파일(`.state.json`)에 적혀, 다시 돌리면 건너뜁니다. 내용이 같은 자료는 서버가 받지 않습니다.
   - 가져온 변경은 Yggdrasil Diff에 원래 시각과 메모로 보이고, 변경 로그에는 실제로 넣은 시각으로 남습니다.

- 받는 형식: PDF, MD, TXT, HWP·HWPX, Word(`.docx`), 발표 자료(`.pptx`), 엑셀(`.xlsx`), 코드·설정 파일, 실행 기록(`.log`). 파일 하나는 200MB까지입니다.
- 사진·영상·센서 기록은 넣어도 찾을 글이 없어 받지 않습니다. 비밀번호나 키가 든 파일은 넣기 전에 빼세요(넣은 자료는 요약을 위해 Claude로 보내지고 팀원도 볼 수 있습니다).

