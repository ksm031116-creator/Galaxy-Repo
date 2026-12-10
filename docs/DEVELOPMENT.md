# Galaxy Repo 개발 안내

코드를 고치거나 테스트를 돌릴 때 보는 문서입니다. 설계 원칙과 AI 작업 규칙은 [CLAUDE.md](../CLAUDE.md), 구현 설계는 [IMPLEMENTATION_DESIGN.md](IMPLEMENTATION_DESIGN.md)에 있습니다.

## 테스트 돌리기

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

## 서버와 화면의 약속 시험 (계약 시험)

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

## 기능을 더하는 방법 (공유 파일을 고치지 않고 한 줄만 더합니다)

| 더할 것 | 새 파일 | 한 줄 더할 곳 |
|---|---|---|
| HTTP 주소 묶음 | `backend/app/adapters/inbound/http/<기능>.py` (`build_router(container)` 가 `APIRouter` 반환) | `adapters/inbound/http/registry.py` 의 `ROUTER_MODULES` |
| 작업 처리기 | `backend/app/adapters/inbound/worker/<기능>_jobs.py` (`register(registry, container)` 에서 `registry.handler(종류, "ingest"/"ai", 함수)`, 예약 일은 `registry.schedule(이름, 함수)`) | `adapters/inbound/worker/registry.py` 의 `HANDLER_MODULES` |
| 저장소 | `backend/app/adapters/outbound/postgres/<이름>.py` (연결을 받아 저장소를 돌려주는 클래스) | `adapters/outbound/postgres/repositories.py` 의 `REPOSITORY_FACTORIES` (`"documents": PgDocumentRepository`). 쓸 때는 `with uow: uow.documents` |
| 조립 | `backend/app/bootstrap/features/<기능>.py` (`wire(container)`; `container.provide("이름", 객체)`) | `bootstrap/feature_registry.py` 의 `FEATURE_MODULES` |
| 표 | `backend/migrations/versions/` 에 새 순서 파일 (`down_revision` 은 직전 것) | 없음 |

작업 줄의 진짜 구현(작업 표)을 붙이려면 `JobQueue` 포트(`application/ports/jobs.py`)를 구현해 `container.provide("job_queue", ...)` 합니다.

## 폴더 규칙

`domain`은 바깥 라이브러리를 쓰지 않고, `application`은 포트만 쓰고, 프레임워크·데이터베이스는 `adapters`에만 둡니다. 조립은 `bootstrap` 한 곳입니다. `scripts/test.sh lint` 가 이를 검사합니다.

## 자료 넣기 쪽 알아 둘 것

- `GA_EMBEDDER=fake`를 주면 검색용 모델 대신 가짜 숫자를 쓴다(시험용). 기본은 fastembed이고 모델 파일은 `models` 볼륨에 처음 쓸 때 한 번 내려받는다(약 750MB).
- `GA_TEST_MODELS_DIR=/models`를 주고 `tests/integration/test_ingest_e2e.py`를 돌리면 진짜 모델로 한 번 확인한다(수동).
- `WORKER_NAME`(기본 `worker`)은 작업 표의 `locked_by` 이름이다. 켜질 때 이 이름으로 `running`인 작업을 되살린다.
- HWP 5.x는 kordoc에 맡기고, 실패하면 "변환 실패" + 파일 이름 검색으로 둔다. 직접 만든 HWPX에서만 변환을 확인했다.
- `.pptx`·`.xlsx`는 새 라이브러리 없이 ZIP 안의 글이 든 XML만 읽어 변환한다(영상이 든 큰 발표 자료도 메모리에 통째로 올리지 않는다). 파일 하나의 올리기 한도는 200MB다.
- PyMuPDF는 AGPL 라이선스다(개인용 과제에는 문제가 없다). 걸리면 `pypdf`로 바꿀 수 있다.
