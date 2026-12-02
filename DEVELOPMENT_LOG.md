# 개발 기록

단계가 끝날 때마다 한 것, 확인한 것, 남은 것을 적는다. 새 기록은 위에 쌓는다.

## 나무에 "바로 든 자료만" 고르기 (`feat/ygg-tree-direct`, 서버만, 2026-12-01 밤)

### 한 것
- `GET /api/yggdrasil/tree`에 `direct_category_ids`(쉼표 문자열, 최대 50개)와 `max_per_category`(1~80, 기본 12)를 더했다. 그 카테고리에 바로 든 자료만, 카테고리마다 따로 변경이 많은 순(같으면 최근 순)으로 고르고, 가지는 그 카테고리 자신이다. 값이 없으면 지금과 같다.
- 고르기는 창 함수(`row_number() over (partition by category_id ...)`, `count(*) over ()`) 쿼리 한 번. 이력은 지금 나무와 같은 빠른 길.
- 계약 기록 `ygg_tree_direct.json`, `docs/API_CONTRACT.md` 나무 줄.

### 확인한 것
- 단위·린트·통합 통과. 규모 시험(자료 1,250·변경 2,700)에서 카테고리 12개 × 12개 요청 0.090초.

### 남은 것
- 화면 쪽 연결(다른 작업자 몫).

## 두 번째 화면을 "누른 가지가 그대로 확대된 모습"으로 (`feat/ygg-branch-zoom`, 화면만, 2026-12-01 밤)

### 한 것
- 카테고리를 누르면 줄기부터 새로 선 나무 대신 **그 가지**가 나온다(`core/branchScene.ts`, `core/layout.ts` 의 `layoutBranch`, `ui/drawTree.ts`, `ui/TreeCanvas.tsx`). 원가지는 앞 화면에서 그 가지가 뻗은 방향으로 아래 구석 밖에서 들어오고, 곁가지는 구슬(더 들어갈 곳) 또는 작은 마디 가지(마지막 단계), 마지막 단계 카테고리는 큰 마디 잔가지만. 질감은 첫 화면과 같다. 규칙은 `docs/YGGDRASIL_DIFF.md` §6.
- 들어가기(누른 가지 쪽으로 0.45초 확대) → 새 화면(0.92배에서 0.2초) / 나오기(방금 있던 가지 자리에서 크게 시작해 0.3초, 첫 화면 포함). 움직임 줄이기면 바로.
- 나무 경로에 `direct_category_ids`·`max_per_category` 를 화면 쪽(타입·실제 클라이언트·가짜 서버·demo)에 넣었다. **서버 구현은 다른 작업자 몫**이다. 화면은 overview 를 언제나 받는다.
- 저장 공간 카드는 첫 화면에만, 마디 범례는 마디가 있는 화면에서 가지가 들어오는 구석의 반대쪽 아래에.
- 옛 배치·이름표 자리 찾기(`layoutTree`, `placeBoughLabels`, `labelLevels`, `placeLabels`)와 그 시험을 지웠다(이유는 커밋 본문).

### 확인한 것
- 화면 시험 전체와 타입 검사 통과.
- 가짜 자료로 띄워 직접 봄(나무 칸 약 1080×560): 맨 위 카테고리(구슬 곁가지 2개), 구슬+마디 곁가지 섞임, 마디 곁가지 4개, 마지막 단계 자료 5개·80개, 곁가지 11개, 오른쪽으로 뻗는 가지. 들어가기 확대 중간 장면을 캡처로 확인.

### 남은 것
- 서버 `direct_category_ids`·`max_per_category`.
- 곁가지가 많으면(11개) 가지가 깃털처럼 세로로 길어 칸 가운데만 쓰고 글자·마디가 작다. 마지막 단계 자료가 적으면(5개) 잔가지가 한 곳에서 빗자루처럼 뻗는다.
- 나오기 움직임은 뒤쪽 탭(초당 1프레임)이라 중간 장면을 눈으로 확인하지 못했다(시험은 통과).

## 첫 화면을 카테고리 나무 한 그루로 (`feat/ygg-overview`, 화면만, 2026-12-01 밤)

### 한 것
- 카테고리를 고르지 않았을 때는 변경 마디 대신 카테고리 나무를 그린다(`core/overviewTree.ts`, `ui/drawOverview.ts`, `ui/OverviewCanvas.tsx`). 소유자가 승인한 예상 그림의 계산·그리기를 옮기고 실제 자료에 맞게 일반화했다(`docs/YGGDRASIL_DIFF.md` §6.1).
- 가지(구슬·이름표·큰 가지)를 누르면 0.45초 확대한 뒤 그 카테고리로 들어가 지금의 변경 마디 나무가 보인다. 움직임 줄이기면 바로. 카테고리마다 진짜 버튼이 있다.
- 새 경로 `GET /api/yggdrasil/overview`를 화면 쪽(타입·실제 클라이언트·가짜 서버·`?demo`)에 넣었다. **서버 구현은 아직 없다**(다른 작업자 몫). 서버가 없으면 첫 화면에 오류 문구가 뜬다.
- "맨 위 보기에 변경 마디가 있다"를 전제로 한 기존 시험을 카테고리 안에서 보도록 고쳤다(이유는 커밋 본문).

### 확인한 것
- 화면 시험 전체와 타입 검사 통과.
- 가짜 자료로 띄워 직접 봄: 맨 위 2개(아래 2/13), 1개(아래 6), 5개(아래 3~8), 12개(일부 아래 없음), 좁은 칸(폭 360). 누르면 확대 → 카테고리 안 나무, 길 표시 "전체"로 돌아옴.

### 남은 것
- 서버 `GET /api/yggdrasil/overview`.
- 좁은 칸에서는 글자가 작다(배율 약 0.53). 맨 위 12개 × 아래 30개처럼 아주 많으면 자리 계산이 수 초 걸린다(실제 자료 규모에서는 바로).

## Yggdrasil 첫 화면용 카테고리별 자료 수·변경 수 (`feat/ygg-overview-api`, 2026-12-01 밤)

### 한 것
- 서버에 `GET /api/yggdrasil/overview`를 더했다: 지워지지 않은 모든 카테고리(id 순)와 그 카테고리·아래 카테고리의 휴지통 아닌 자료 수(`documents`), 변경 수 합(`commits`). 화면(`frontend/src`)은 건드리지 않았다.
- 변경 수는 자료별 "버전 수 + 1"이다. `plan_commits`가 처음 넣음 하나와 버전마다 하나씩 변경을 만들기 때문에 나무의 `total_commits`·변경 목록 건수와 같은 수다. 본문·변경 목록을 만들지 않고 쿼리 한 번으로 센다.
- `docs/API_CONTRACT.md`에 Overview를 적고, 계약 기록 `ygg_overview.json`을 만들었다.

### 확인한 것
- 단위(3단계 합침, 휴지통 제외, 빈 카테고리 0, 지운 카테고리 빠짐, 나무 합·log 건수와 같음), 통합(응답 모양, log를 끝까지 넘긴 건수와 같음, 로그인 없으면 401), 폴더 의존 방향 검사 4개 통과.
- 규모 시험(자료 1,250·변경 2,700, `GA_SCALE_TEST=1`): overview 0.054초. 처음 구현(자료마다 변경 목록을 만들어 개수 세기)은 0.423초여서 바꿨다.

### 남은 것
- 실제 서버(자료 1,229건)에서는 재 보지 않았다. 화면 쪽 계약 시험에는 `ygg_overview` 검사기가 아직 없다(화면 작업자 몫).

## 가지 확대 화면 다듬기: 이름표 자리, 색·질감, 밑동 (`fix/ygg-detail-polish`, 2026-12-01 밤)

### 한 것
- 곁가지 이름표를 자기 곁가지 옆에 둔다(규칙은 `docs/YGGDRASIL_DIFF.md` 6절 표의 "이름표", 증상은 `BUGFIX_LOG.md`). 구석 카드 밑에도 놓지 않는다.
- 원가지·큰 가지를 첫 화면과 같은 얼음빛 색(고른 카테고리의 맨 위 조상)과 두 겹 + 번짐 질감으로 그린다(`TreeCanvas` 의 선택 값 `tint`). 원가지 밑동이 아래로 갈수록 넓어진다.

### 확인한 것
- 화면 시험 603개, 타입 검사 통과.
- 가짜 자료 미리보기(1000×760): 곁가지 5개 — Papers 왼쪽 가지 옆, Code 가운데, Slides 위, Notes 오른쪽, Meetings 오른쪽 아래 가지 옆(저장 공간 카드 바로 위). 곁가지 3개(변경 6~40개) — Papers·Notes·Code 가 각자 가지 옆, 갈림 위에 쌓이지 않음. 곁가지 1개 — 이름표가 밑동이 아니라 가지 중간 옆. Marketing(색 0, 청록)과 Science(색 1, 연보라)가 다른 색으로 그려진다.

### 남은 것
- 처음 배율(가로로 넓은 칸에 세로로 긴 나무)은 손대지 못했다.
- 곁가지 11개처럼 빽빽한 가지는 전체 보기에서 이름표가 마디 몇 개를 가린다. 이름표가 겹치지 않게 놓다 보니 가지에서 떨어져 가는 선으로 이어진 것이 있다.
- 실제 서버 자료(category 93, 38, 6)로는 다시 보지 못했다.

## 가지 확대 화면의 나무 모양 배치 (`feat/ygg-branch-detail`, 2026-12-01 밤)

### 한 것
- 카테고리를 골랐을 때 보이는 "가지 확대 화면"을 부채꼴에서 나무 가지 모양으로 다시 만들었다(규칙은 `docs/YGGDRASIL_DIFF.md` 6절, 증상·원인은 `BUGFIX_LOG.md`). 바닥 동심원·뿌리는 이 화면에서 그리지 않는다. 첫 화면(큰 나무)은 다른 작업에서 만든다.
- 곁가지 이름표는 처음 갈라지는 곳에 두고 겹치면 위로 비켜 선다. 다른 카테고리로 들어가면 처음 위치로 다시 맞춘다. `TreeCanvas`의 받는 값·버튼·testid는 그대로.
- `?demo`에 `&boughs=K&levels=3&commits=6-40`을 더했다(기본값은 예전과 같다).

### 확인한 것
- 화면 시험 537개, 타입 검사 통과.
- 빌드한 화면(가짜 자료, 1440×900): (a) 곁가지 5개·자료 80개 — 굵은 원가지가 아래에서 올라와 두 갈래로 나뉘고 다시 여러 높이에서 좌우로 갈라지는 나무. (b) 곁가지 2개·자료 80개(변경 6~40개) — 왼쪽 큰 곁가지가 비스듬히 길게 뻗고 양옆으로 잔가지 묶음이 달려 침엽수 가지(고사리 잎)에 가깝다. 오른쪽 작은 곁가지는 둥근 수관. (c) 곁가지 1개·자료 12개 — 원가지 한 번 갈라진 뒤 위쪽에 잔가지 묶음 셋이 붙어, 자료 가지가 비교적 가까운 자리에서 뻗는 싸리비 느낌이 조금 남는다. (d) 곁가지 11개·자료 60개 — 큰 곁가지 하나는 왼쪽으로, 작은 곁가지 9개는 오른쪽으로 이어지는 줄기를 따라 차례로 붙어 이름표 9개가 그 줄기 위에 세로로 쌓인다(겹치지는 않지만 줄기를 가린다).
- 확대해 보면 자료 가지마다 마디가 한 줄로 따로 보이고, 이름표 버튼으로 아래 카테고리에 들어간다.

### 남은 것
- 실제 서버 자료로는 보지 못했다. 자료 가지가 길면(변경 40개 = 약 620px) 그림의 대부분이 잔가지라 큰 가지가 상대적으로 작게 보인다.
- 이름표가 가지 위에 바로 놓여 가지 일부를 가린다.

## 나무 배치와 범례 접기를 실제 자료로 확인 (본줄기, 2026-12-01 밤)

### 한 것
- `feature/tree-spacing-legend`(자료마다 자기 각도 칸을 받는 부채꼴 배치, 두 화면의 범례 접기)를 합쳤다.
- 맨 위 보기가 여전히 빽빽해서, 화면이 한 번에 청하는 자료 수를 200개에서 80개로 줄였다(`yggdrasil/core/treeQuery.ts`).

### 확인한 것 (실제 서버, 자료 1,229건)
- `연구 › 자율 지게차`(118건 중 80건)와 `연구 › 복원력`(47건): 가지가 하나씩 떨어져 있고 마디가 줄지어 보인다. 큰 가지(조사·문서, 코드, 논문 등)별로 구역이 나뉜다.
- 맨 위 전체(80건): 가지와 마디가 구분된다.
- 범례 접기: 두 화면에서 접으면 알약 모양만 남고, 다른 화면으로 갔다 와도 접힌 채다.
- 타입 검사 통과, 화면 시험 510개 통과. 서버 코드는 바뀌지 않았다.

### 남은 것
- `OWNER_QUESTIONS.md`의 U24.

## 나무 가지 간격과 범례 접기 (`feature/tree-spacing-legend`, 2026-12-01 밤)

### 한 것
- Yggdrasil Diff 나무를 "자료마다 자기 각도 칸을 받는 부채꼴"로 바꿨다(자세한 내용은 `BUGFIX_LOG.md`, `docs/YGGDRASIL_DIFF.md` 6절). 위쪽 ±85°, 큰 가지 구역은 자료 수에 비례(최소 몫, 틈 칸 1.5개), 고리 반지름 `max(230, 16px / 가장 좁은 칸)`, 마디는 곧은 방사선 위, 곁가지 없앰. 작게 볼 때(배율 0.6 미만) 마디는 또렷한 점(최소 3px), 이름표는 가까우면 높낮이를 번갈아 준다.
- 전체 구조와 Yggdrasil Diff 의 범례를 접을 수 있다. 접은 상태는 화면마다 따로 기억한다.

### 확인한 것
- 가짜 자료 화면(`VITE_FAKE_API=1`, 포트 5199)에서 `?demo=60`: 방사선이 서로 떨어져 있고 마디가 가지마다 줄지어 보인다. `?demo=200`(마디 2,930개): 전체 보기에서도 방사선과 점이 구분되지만 고리 근처는 촘촘하다(이웃 마디 화면 간격 약 4px). 확대하면 또렷하다. 초당 55장(브라우저 창 안 화면 흉내 1440×900, 화면 배율 2).
- 범례 접기: 두 화면 모두 버튼으로 접으면 제목 알약만 남고, 새로 고쳐도 접혀 있다. 전체 구조에서 범례를 접은 채 캔버스 이름표를 눌러 카테고리로 들어갔다.
- 보지 못한 것: 실제 서버 자료(1,229건)로 그린 나무, 확대·이동을 손으로 오래 조작한 느낌.

### 남은 것
- 자료 200개 전체 보기는 화면 높이에 맞춰지므로 촘촘하다. 더 띄우려면 화면을 키우거나 카테고리로 들어가야 한다.

## 실제 자료 넣기와 그에 따른 수정 (본줄기, 2026-12-01 오후~저녁)

### 한 것
- 연구실 폴더(자율 지게차, 복원력) 165건, 수업 자료 폴더 278건을 넣었다. 과제 저장소 4개(기말·중간·2주차·캠퍼스 마켓)의 git 이력을 파일별 변경으로 넣었다.
- 넣는 데 필요해서 만든 것을 차례로 합쳤다: 새 형식(pptx·xlsx·log)과 200MB 한도, 가져온 이력(원래 시각·메모·AI 건너뛰기), 분류 뿌리와 제목, 빈 카테고리 지우기, Yggdrasil 대량 자료 속도, 카테고리를 눌러 확대(전체 구조의 계층 배치 포함).
- 소유자 지적을 반영했다: 마케팅 카테고리 없애기, 연구 아래를 `과제 > 자료 종류`로 나누기, 나무의 양 끝 가지 올리기.
- 도구: `scripts/import_folder.py`(목록대로 올리기, 끊겨도 이어받기), `scripts/git_history_manifest.py`(git 이력을 목록으로).

### 확인한 것 (실제 서버)
- 형식: 137MB 발표 자료 1.7초, 엑셀, 745KB 실행 기록, 실제 한글(HWP 5.x) 3건이 변환된다. 논문 PDF 31개 중 3개가 메모리 1GB에서 실패해 제한을 2GB·180초로 올린 뒤 모두 변환됐다.
- 분류: 연구실 자료는 `연구 > 자율 지게차 > 논문·코드·조사·문서·회의 자료·데이터·실행 기록`, `연구 > 복원력 > 회의록·회의 자료·논문·조사·문서·참고 자료·데이터·시나리오`로, 수업 자료는 `학습 > 과목`으로 들어갔다.
- 이력: `dock_control_node.py`는 변경 11개가 8월 15일~21일의 원래 시각과 원래 파일 이름으로 보인다. git에서 온 파일은 커밋 시각과 "커밋 번호 + 제목"이 메모로 보인다.
- 속도: 자료 454개에서 변경 목록 0.2~0.3초, 나무 0.25초(고치기 전에는 자료 168개에서 1.2초). 시험용 규모(자료 1,250·변경 2,700)에서는 14.6초 → 0.3초.
- 눌러 확대: 전체 구조 3D·2D에서 `전체 › 연구 › 자율 지게차`로 들어가면 아래 묶음이 크게 보이고 범례·길 표시가 따라 바뀐다. Yggdrasil은 가지 이름표를 누르면 그 안으로 들어간다.
- 나무 모양: 큰 가지 7개·11개에서 양 끝 가지와 긴 가지가 위로 뻗는다.

### 테스트 (본줄기)
- 서버 단위 1,489개, 서버 통합 181개, 화면 457개 통과(넣기가 끝난 뒤의 수정까지 포함해 다시 돌린 값). 타입 검사 통과, 폴더 의존 방향 검사 4개 유지. 검색 품질은 직접 만든 자료 102건과 질문 20개에서 20개 모두 통과(뜻 검색만 쓰면 17개).

### 넣기가 끝난 뒤의 상태 (2026-12-01 18:30쯤)
- 자료 1,229건(연구 165, 학습 1,064), 처리 실패 0건. 버전 1,861개(처음 넣은 것까지 변경 약 3,090개), 가져온 이력 표시 2,523개.
- git 이력: 2주차 과제 3개 파일·버전 14개, 캠퍼스 마켓 3개·6개, 기말 과제 462개·957개(내용이 같은 조사 보고서 1개는 건너뜀), 중간 과제 318개·1,074개. 오류 0건.
- 저장 공간: 버전 본문을 따로따로 저장했다면 25.7MB인데 실제로는 5.4MB(79% 아낌). 객체 1,458개(전체본 604, 차이 854).
- 속도(자료 1,229건): 변경 목록 0.55초, 나무 0.45초, 전체 구조 0.13초.
- 넣은 뒤 찾아 고친 것: 구역을 나눈 발표 자료가 "깨진 파일"로 나오던 것, AI 정리를 건너뛴 자료 910건이 전체 구조의 "처리 중" 고리에 놓이던 것(지금은 0건, 모두 자기 카테고리 묶음 안).

### 남은 것
- `OWNER_QUESTIONS.md`의 U17~U23. 가져오기 도구에는 자동 시험이 없다.

## 카테고리로 확대해 들어가기 (FR118, `feature/category-drilldown`, 2026-12-01)

### 한 것
- 서버 계층 배치(`domain/galaxy_hierarchy.py`): 별 원 = max(16 x 0.75^(깊이-1), 5 x √자료 수), 간격 = 24 x 0.5^(깊이-1). 묶음 반지름을 아래에서 위로 계산하고, 부모 별 원 둘레에 형제 묶음을 번호 순으로 D3 `packSiblings` 앞줄 방법으로 붙여 놓는다(겹침 없음). 새 카테고리는 `next_center`(다음 자리, 기존 중심 그대로). 다시 배치(`relayout`)는 새 규칙으로 전체를 놓는다. 마이그레이션 없음.
- `GET /api/galaxy` 카테고리에 `radius`(저장된 별·아래 중심에서 잰 묶음 반지름), `total_document_count`. 처리 중 고리는 전체 묶음 바깥.
- 화면: 초점 카테고리(주소 `?category=`, 뒤로 가기·Esc·길 표시로 한 단계씩)를 3D·2D·목록이 함께 쓴다. 범례·이름표·2D 원을 누르면 들어간다. 3D 는 카메라가 묶음에 맞춰 날아가고 바깥 별은 12% 밝기, 범례는 바로 아래 카테고리(새 색)와 바로 든 자료 수. 별 40개 이하면 제목 이름표. 가짜 은하는 3단계.
- Yggdrasil: 큰 가지 이름표가 버튼(그 카테고리로 들어가기), 나무 위 길 표시. 길 표시는 `components/category-trail.tsx` 공용.

### 확인한 것
- 단위 1,487, lint 4개, 화면 454, 타입 검사 통과. 통합 179 통과, 모양 견주기 1개만 실패(의도한 응답 변경, 아래 "남은 것").
- 규모: 카테고리 206·별 2,045 에서 `GET /api/galaxy` 계산 138~146ms. 계층 배치 계산(카테고리 201개) 1초 미만 시험 통과.
- 빌드한 화면을 가짜 자료로 띄워 눈으로 봤다(`?demo=5000`, `?demo=600&category=12`, Yggdrasil 가짜 API): 범례·이름표 누르기, Esc, 2D 가 같은 초점, 맨 아래 제목 이름표, Yggdrasil 이름표 누르기·길 표시. 별 5,000개 30초 평균 60.0fps(전체·초점 안 모두, 내장 Intel Iris Xe).

### 남은 것
- 서버 기록(`frontend/tests/fixtures/server/*.json`)은 다시 만들지 않았다. 합친 뒤 `scripts/test.sh record-fixtures` 로 다시 기록하면 `test_contract_fixtures` 가 통과한다.
- 합친 뒤 실제 서버에서 `POST /api/galaxy/relayout` 을 한 번 돌려야 기존 카테고리·별이 새 규칙으로 놓인다(그 전에는 옛 자리 그대로이고, 화면은 옛 자리에서 잰 radius 로 맞춘다).
- AI 안내 줄이 보일 때 은하 칸이 화면보다 조금 길어 아래 버튼을 누르면 본문이 39px 쯤 스크롤되고, 그러면 길 표시가 안내 줄 아래로 가려진다(전부터 있던 높이 문제, 고치지 않음).

## Yggdrasil Diff 규모 개선 (`perf/yggdrasil-scale`, 2026-12-01)

### 한 것
- 변경 목록·나무를 본문 없이 본문 지문만으로 만든다(번호는 그대로). 줄 수는 `diff_stats` 표에 한 번 세어 두고 쓴다. worker 예약 고리가 1분마다 모자란 줄 수를 채운다(`fill_diff_stats`, 20초 한도). 차이 보기는 두 본문만 꺼낸다.
- 마이그레이션 0016: `diff_stats`, `document_texts.body_hash`(트리거). `down_revision` 은 마지막 커밋에서 `0015_category_root` 로 바꿨다.
- 나무: 변경 많은 자료부터 200개, `?category_id=`(바로 아래 카테고리를 큰 가지로). 화면: 카테고리 고르기가 나무에도 적용(`?category=`), 경로로 보이는 고르기, 잘림 안내 문구.

### 확인한 것
- 규모 시험(자료 1,250개·변경 2,700개): 고치기 전 `log?limit=50` 14.6초 → 0.295초, `tree` 0.243초(고치기 전 0.7초는 변경 1개짜리 자료만 골라서였다), `log?category_id=` 0.6초 → 0.047초.
- 단위 1,368, lint 4개, 통합 169, 화면 436, 타입 검사 통과(0016 을 0014 에 이은 상태에서. 0015 로 바꾼 마지막 커밋은 이 폴더만으로는 마이그레이션이 돌지 않아 시험하지 못했다).

### 남은 것
- 실제 서버에는 올리지 않았다. 합친 뒤 마이그레이션 0016 이 돌고, worker 가 켜지면 1분마다 기존 자료의 줄 수를 채운다(채우기 전 첫 요청들은 그 쪽의 줄 수를 직접 세므로 조금 느릴 수 있다).
- `application/ingest/pipeline.py` 는 고치지 않았다.

## 카테고리 지우기 (FR18의 지우기, `feature/category-delete`, 2026-12-01)

### 한 것
- `DELETE /api/categories/{id}`: 소유자만(팀원 403). 그 카테고리와 아래 카테고리를 `deleted_at`으로 함께 지운다. 살아 있는 자료(휴지통 제외)가 있으면 409 `category.not_empty`(`detail.document_count`), 미분류는 409 `category.protected`, 없는·이미 지운 번호는 404. 감사 기록 `category.deleted`(경로, 함께 지운 아래 카테고리 수).
- 구조: 판단 `domain/category_delete.py`, 흐름 `application/categories/delete.py`, HTTP `adapters/inbound/http/categories.py`(+registry 한 줄). 마이그레이션 없음.
- 화면: 카테고리 화면에서 자료 0개인 카테고리에 소유자만 "카테고리 지우기"(확인 창, 목록 새로 고침, 알림). 오류 문구는 ko/en 언어 파일. 가짜 API도 같은 규칙.
- 목록·은하·나무는 이미 `deleted_at`을 보거나(목록·은하) 살아 있는 자료에서만 만들어져서(나무) 조회는 고치지 않았다. 휴지통 복원은 기존 규칙(`resolve_restore_category`)이 지운 묶음에서도 맞게 돈다(시험으로 확인).

### 남은 것
- 실제 서버(돌고 있는 컨테이너)에는 올리지 않았다. 합친 뒤 이미지를 다시 만들어야 화면에 나온다.

## 분류 뿌리와 가져올 때 제목 (FR116, FR117, `feature/category-root`, 2026-12-01)

### 한 것
- 올리기(`POST /api/documents/files`)에 `category_root`(`학습 > 텍스트 처리`)와 `title`을 더했다(소유자만). 뿌리 경로는 AI 정리가 새 경로를 만들던 코드를 `ensure_category_path`로 꺼내 같이 쓴다. 자료는 올리자마자 뿌리에 놓이고 잠기지 않는다. `title`은 처음부터 자료의 제목이다(파일이 여럿이면 400).
- 마이그레이션 0015: `documents.category_root_id`(카테고리가 지워지면 SET NULL). 지워지거나 합쳐진 뿌리는 "뿌리 없음"으로 본다.
- AI 정리: 모델에게 뿌리와 그 아래만 보이고 지시문에 뿌리 경로 한 줄을 더했다. 답을 받은 뒤 서버(`domain/category_root.enforce_root`)가 뿌리 밖 선택을 뿌리로, 뿌리로 시작하지 않는 새 경로는 앞에 뿌리를 붙여(깊이 초과는 뒤를 잘라) 되돌린다.
- 재정리: 뿌리가 있는 자료를 뿌리 밖으로 보내는 합치기와 뿌리인 카테고리 자체를 합쳐 없애는 것, 뿌리 밖 하위 카테고리로 자료를 옮기는 나누기는 그 동작(또는 그 자료)만 건너뛴다.
- `PATCH /api/documents/{id}`의 `category_root`(글 또는 null, 소유자만): 버전은 만들지 않고, 현재 카테고리가 뿌리 밖이면(사람이 잠근 자료 제외) 뿌리로 옮기며 이때만 이전 상태 버전과 감사 기록이 남는다. `GET /api/documents/{id}`에 `category_root`.
- 문서: PRD FR116·FR117, `docs/IMPORT.md` 6절, `docs/API_CONTRACT.md`.

### 확인한 것
- 단위·lint·통합은 보고서에 실제 출력을 적었다. 응답 모양 견주기(`test_contract_fixtures.py`)는 DocumentDetail 에 칸이 늘어 실패할 수 있다. 기록 파일은 다시 만들지 않았다.

### 남은 것
- 합친 뒤 `scripts/test.sh record-fixtures`로 기록을 한 번에 다시 만든다. 가져오기 도구(`scripts/import_folder.py`)가 새 항목을 보내게 하는 일은 하지 않았다.

## 새 파일 형식과 200MB 한도 (feature/import-formats, 2026-12-01)

### 한 것
- `.pptx`(슬라이드별 제목·글·표·발표자 노트), `.xlsx`(시트별 표, 200행×30열, 수식은 저장된 값, 날짜는 YYYY-MM-DD), `.log`(코드 파일 길)를 받는다(FR110~FR112). 올리기 한도 100MB -> 200MB(FR113).
- pptx/xlsx 는 표준 라이브러리 `zipfile`+`xml.etree`로 글이 든 XML 항목만 읽는다. 의존성 변경 없음.
- ZIP 폭탄 검사: pptx/xlsx 는 XML 항목 합계 50MB(`ZIP_MAX_XML_BYTES`)로 막고, 미디어는 세지 않는다. docx/hwpx 는 기존 전체 200MB 합계 그대로.
- 암호 건 pptx/xlsx(OLE 서명)는 `convert.encrypted`, 깨진 ZIP은 `convert.corrupt`.

### 남은 것
- 실제 107MB·137MB 발표 자료로 한 변환은 이 환경에서 확인하지 못했다(시험은 더미 230MB 영상 항목으로 확인).

## 가져온 이력 (FR114, `feature/imported-history`, 2026-12-01)

### 한 것
- 올리기 두 요청(`POST /api/documents/files`, `POST /api/documents/{id}/revisions`)에 선택 항목 `authored_at`·`note`·`analyze`를 더했다. 소유자만 쓰고(팀원 403), 틀린 값은 아무것도 저장하기 전에 400 `request.invalid`로 거절한다.
- 순서 파일 0014 `change_marks`와 저장소 어댑터. 처음 넣은 변경은 `version_no = 0`, 새 버전은 그때 만든 버전 행의 번호. 자료를 완전히 지우면 함께 지워진다.
- `analyze=false`면 변환 작업 payload에 싣고, 변환·색인 뒤 AI 작업 없이 `done`으로 끝낸다(`indexing -> done` 전이 허용, 변환 실패면 `convert_failed`). 토큰이 없어 기다리는 `waiting_ai`와 섞이지 않는다. 나중에 `reanalyze`로 정리할 수 있다.
- Commit에 `note`·`recorded_at`. 표시에 `authored_at`이 있으면 `at`은 그 시각. 변경 번호·`seq`·종류 맞춤은 실제 시각과 내용으로만 정한다. 변경 목록은 `at` 기준 최근 것부터, 동률은 자료 번호·`seq`, cursor는 (`at`, 자료 번호, `seq`) 키로 바꿨다. 감사 기록의 시각은 그대로이고 detail에만 `authored_at`·`note`를 남긴다.
- 화면: 변경 목록 줄(고정폭 한 줄 말줄임 + 글자 표시 "가져온 이력"), 차이 보기 머리말(메모, 넣은 때), 나무 마우스 올림 글(메모). 가짜 API와 데모에도 같은 칸.

### 확인한 것
- 단위·lint·화면·타입 검사·통합: 보고서에 실제 출력을 적었다. 응답 모양 견주기(`test_contract_fixtures.py`, `server-fixtures-yggdrasil.test.tsx`)는 기록 파일을 다시 만들지 않았다.

### 남은 것
- 합친 뒤 `scripts/test.sh record-fixtures`로 기록을 한 번에 다시 만든다(Commit의 새 칸 두 개).

## Yggdrasil Diff 합치기와 실제 서버 확인 (본줄기, 2026-12-01)

### 한 것
- 서버 갈래(`feature/yggdrasil-backend`), 화면 맞추기(`fix/yggdrasil-frontend-align`), 응답 기록(`test/yggdrasil-contract-fixtures`), 되돌리기 수정(`fix/restore-full-state`)을 차례로 본줄기에 합쳤다. 충돌은 없었다.
- 실제 서버(진짜 Claude 포함)에서 확인하다 찾은 것을 고쳤다: 되돌리기가 본문·원본 파일·분류 이유를 안 돌리던 것, 코드 파일의 줄 수·줄 번호가 코드 울타리 때문에 밀리던 것, "owner이(가)" 같은 어색한 문구, 범례가 큰 가지 이름표를 가리던 것.
- 16시간 동안 CPU를 다 쓰며 남아 있던 옛 테스트 컨테이너 2개를 지웠다(`BUGFIX_LOG.md`).

### 확인한 것 (실제 서버, 127.0.0.1:8000)
- 순서 파일 0013 적용: 0012 → 0013, 자료 3건·버전 3건 그대로. 적용 전에 `pg_dump`로 백업을 떠 두었다.
- 파이썬 파일(16줄) 올리기 → AI 정리 → 같은 파일 다시 올리면 409 `revision.unchanged` → 고친 파일(21줄)을 새 버전으로 → AI 다시 정리. 변경 목록에 `created +16`, `analyzed`, `revision_uploaded +5 −0`, `analyzed`가 차례로 생긴다.
- 차이 보기: 원본 파일 "303 B → 445 B"와 지문, 본문 `+5 −0`, 줄 번호가 실제 파일과 같다(4번 줄이 `def total(items):`). 한 줄 보기와 나란히 보기, "바뀌지 않은 N줄 접힘" 표시.
- 처음 올린 시점의 원본 내려받기: 303바이트, 올린 파일과 바이트까지 같다. 모든 변경의 원본이 각 시점의 파일이다.
- 되돌리기(고친 뒤): 처음 변경으로 → 제목·분류·분류 이유·본문·원본 파일이 처음 모습. 새 버전 변경으로 → AI가 붙인 제목과 분류, 본문과 원본이 새 버전 모습. 화면의 "이 버전으로 되돌리기" 버튼으로도 확인했다(확인 창, 완료 알림, 새 HEAD 선택).
- 저장 공간(확인 시점): 버전 본문을 따로따로 저장했다면 2,328바이트인데 실제로는 객체 2개(전체본 1, 차이 1) 373바이트다(84% 아낌). 내용이 같아 새로 저장하지 않은 횟수는 4번이다.
- 나무 화면: 큰 가지 = 맨 위 카테고리, AI 변경은 보랏빛 마름모, 되돌리기는 호박빛 고리. 주소에 `?doc=4&commit=…`를 넣으면 그 변경이 바로 열린다.

### 테스트 (본줄기)
- 서버 단위 1,237개, 서버 통합 148개, 화면 411개 통과. 폴더 의존 방향 검사 4개 유지. 검색 품질은 직접 만든 자료 102건과 질문 20개에서 20개 모두 통과(뜻 검색만 쓰면 17개).

### 남은 것
- `OWNER_QUESTIONS.md`의 U12~U16.

## 되돌리기가 전체 모습으로 (fix/restore-full-state)

### 한 것
- "이 버전으로 되돌리기"가 제목·요약·핵심 단어·카테고리·분류 이유·잠금에 더해 **본문과 원본 파일**까지 그 변경 직후 모습으로 돌아간다. 본문·원본 칸이 없는 스냅샷은 뒤 스냅샷 중 가장 가까운 값으로 채운다(`domain/versions.py` 의 `fill_snapshots`/`snapshot_at`, 변경 목록 `commits._states` 와 같은 함수를 쓴다).
- 되돌리기 직전 스냅샷에 `original` 을 넣고, 원본이 바뀌면 `set_original(..., reconvert=False)` 로 원본 정보를 되돌린다. 바뀐 항목에 `original` 이 들어가며 글이 같고 파일만 달라도 건너뛰지 않는다.

### 확인한 것
- 단위 1,233 통과, lint 4개 유지, 통합 148개 통과(새 흐름 시험 포함). 옛 원본 파일은 자료가 살아 있는 동안 어떤 스냅샷이 가리켜 지워지지 않음을 코드로 확인(`gc.py`, `guarded_blobs.py`, `purge.py`).

### 남은 것
- 파일이 디스크에서 사라진 경우의 `version.original_missing` 은 만들지 않았다(보존이 보장되므로).

## Yggdrasil Diff 서버 (feature/yggdrasil-backend)

### 한 것

- **Git 방식 저장(FR105)**: `domain/line_delta.py`(줄 단위 복사/새 줄 차이, zlib, 지문), `application/objects/store.py`(같은 내용은 한 번만, 앞 버전과의 차이만, 차이 사슬 10 초과면 전체본), 포트 `ports/objects.py`, PostgreSQL `objects`·`object_stats`(마이그레이션 0013). 버전 스냅샷의 본문은 `body_hash`만 남기고 객체로 옮겼다. 쓰는 곳(고치기, AI 정리)과 읽는 곳(버전 목록·보기·되돌리기)은 `SnapshotBodies`(`adapters/outbound/postgres/snapshot_bodies.py`) 하나를 거치므로 API 응답은 같다. 0013 은 기존 인라인 본문을 객체로 옮기고(여러 번 돌려도 같다), 내리기(downgrade)는 본문을 스냅샷에 다시 넣는다.
- **커밋·차이**: `domain/commits.py`(스냅샷+지금 상태+변경 로그 → 커밋 목록, 번호는 sha256(앞 번호+상태) 앞 7글자, 겹치면 그 자료의 모든 번호를 더 길게), `domain/text_diff.py`(difflib, 앞뒤 3줄, 5000줄 초과 잘림).
- **새 버전 올리기(FR103)**: `POST /api/documents/{id}/revisions`, `GET /api/documents/{id}/revisions/{commit_id}/original`. 이전 상태를 스냅샷에 남기고(그 스냅샷에 `original` = 그때의 원본 지문·이름·크기) 새 원본으로 바꾼 뒤 기존 변환→색인→AI 정리 길로 보낸다(잠금은 AI 정리가 이미 지킨다).
- **코드 파일(FR104)**: 설계의 확장자를 `domain/code_files.py`가 언어 이름이 붙은 코드 울타리로 바꾼다(.ipynb는 Markdown·코드 칸만). UTF-8/CP949, 기존 크기·시간 제한 그대로.
- **API(FR100~FR106)**: `GET /api/yggdrasil/tree|log|diff|storage`.
- **정리(FR108)**: 작업 `gc_objects`(변환 줄)가 참조 수를 실제 스냅샷에서 다시 센 뒤 참조 0이고 다른 객체의 기준이 아닌 객체를 지우고, 어떤 자료·변경도 가리키지 않는 원본 파일(1시간보다 오래된 것)을 지운다. 완전 삭제 뒤와 하루 한 번 들어간다. 원본 파일 삭제는 `ReferenceGuardedBlobs`가 다른 변경이 아직 가리키면 건너뛴다.

### 결정

- 차이 기준 객체는 지우지 않고 **남긴다**(위에 얹힌 차이를 다시 쓰지 않는다). 참조 0인 기준 객체는 그 위의 객체가 사라지면 다음 정리에서 함께 사라진다.
- 원본 파일 정보는 `objects`가 아니라 자료·스냅샷의 `original`로 센다(저장소 카드의 `originals`). 표의 `kind='file'`은 쓰지 않는다.
- 새 버전을 올려도 되돌리기(FR71)는 원본 파일을 되돌리지 않는다(본문·제목 등만). 그래서 되돌리기 커밋의 원본은 그 시점의 현재 원본이다.
- 되돌리기 커밋의 `fields`가 `body_markdown`을 담는 것은 되돌린 버전의 스냅샷에 본문이 있을 때만이다(AI 정리 직전의 스냅샷에는 본문이 없다).
- 커밋 종류는 같은 트랜잭션의 변경 로그(같은 시각)로 알아내고, 없으면 AI·변경 묶음이면 analyzed, 아니면 edited.

### 알아 둘 것

- 작은 코드 파일(200자 미만)은 기존 규칙대로 `convert.short` 품질 메모가 붙는다.

## 두 서버 작업 줄 합치기와 처음부터 끝까지 확인 (2026-11-30, 브랜치 `feature/search-ai`)

### 한 것

- `main`(변환 줄, 화면, 도메인 리뷰 수정)을 합치고 겹치던 장치를 하나로 정리했다.
  - AI 상태: `ai.token_present`(worker가 1분마다), `ai_paused_until`, `ai_paused_reason` 하나만. `/api/status`, `POST /api/answers`(503 판단), AI 실패 때의 멈춤 기록이 모두 이것을 쓴다. `ai.worker_state`, `ai.pause_reason`은 지웠다.
  - 기다리던 작업 되돌리기: `JobQueue.release_due_waiting`(변환 줄 예약 일) 하나만.
  - DocumentSummary: `application/documents/views.summary_view` 하나만. 검색 결과도 같은 줄 모양으로 만든다.
  - 바깥 프로그램 실행: `ProcessRunner`(+`stdin`) 하나만. Claude 어댑터도 이것을 쓴다.
  - 오류 모양: 요청 검사 403, `/api` 404(그리고 `/api` 자체), 405, 입력 오류 400 `request.invalid`까지 모두 `{"error": {"code", "detail"}}`. HEAD는 GET처럼.
- `Chunk.index_text`(제목 경로 + 본문)를 색인의 두 글자 묶음·뜻 숫자와 검색의 낱말 일치에 함께 쓴다. 본문 빈 조각은 발췌로 제목 경로를 보이고 답변에는 보내지 않는다.
- 색 번호 0~9, 변환 실패 여부·이유는 analyze payload에서 먼저 읽는다, 카테고리 자리 번호가 겹치면 다음 번호로 다시.
- 새 주소: `POST /api/galaxy/relayout`(변환 줄 `relayout` 작업, `domain/relayout.py`), (`GET /api/session`은 main의 계정 작업 것을 쓴다).
- 코드 리뷰 수정(`BUGFIX_LOG.md`): 작업 끝내기가 답변 결과를 지움, worker 고리가 예외 하나에 멈춤·SIGTERM 처리 없음(`init: true`, `stop_grace_period: 135s`), `/%00` 500, DB 주소 인코딩·연결 시간 제한, 표 규칙 0011(자리 번호 유일, 미분류 하나·보호, 파일 지문, 로그인 ID 대소문자), 포기한 변환의 메타 조각.
- 처음부터 끝까지 시험 `tests/integration/test_full_flow_e2e.py`(가짜 Claude 대본, 가짜 Embedder).

### 확인한 것

| 명령 | 결과 |
|---|---|
| `GA_LANE=ai scripts/test.sh build-test` 뒤 `unit` | 670 passed (main의 계정 작업까지 합친 뒤) |
| `GA_LANE=ai scripts/test.sh integration` | 113 passed (처음부터 끝까지 시험 2개 포함) |
| `GA_LANE=ai scripts/test.sh lint` | Contracts: 4 kept, 0 broken |
| `GA_LANE=ai scripts/test.sh fr20` | hit@5 20/20, 짧은 검색어 5/5 |
| `GA_IMAGE=galaxy-archive-app-ai API_PUBLIC_PORT=8012 docker compose -p ga-ai up -d --build` | db·api·worker 모두 healthy (기본 프로젝트·이미지는 건드리지 않음) |
| `/api/health` | `{"status":"ok","database":"up"}` |
| Markdown·DOCX·HWPX 올리기 | 세 건 `created`, 약 35초 뒤(모델 첫 내려받기 포함) 모두 `waiting_ai` + `ai.no_token` |
| 한국어 검색(컨테이너 안에서 UTF-8로) | "감귤 수확"→HWPX 1등, "브랜드의"→DOCX 1등, "먼지 폭풍은 며칠"→MD 1등, HWPX 표 안 낱말 "표머리"도 찾음, `semantic_available: true` |
| `POST /api/answers` | 503 `ai.unavailable` |
| `/api/status` | `ai.reason = ai.no_token`, queue ai 3 |
| `GET /` | 빌드된 화면 index.html (`<title>은하 보관함</title>`) |
| `docker compose stop worker` | 4초, 로그 "worker stopped", 종료 코드 0 |

- 주의: Git Bash의 curl에 한글 검색어를 직접 넣으면 글자가 깨져 결과가 비었다(서버 문제 아님). 컨테이너 안 python으로 다시 재서 위 결과를 얻었다.

**S7 메모리(`docker stats --no-stream`, 자료 3건, 모델을 읽은 뒤)**: api 803 MiB, worker 730 MiB, db 41 MiB. 이미지 2.53 GB.
**뜻 검색 모델**: fastembed가 `Qdrant/paraphrase-multilingual-MiniLM-L12-v2-onnx-Q`(384차원)를 처음 쓸 때 Hugging Face에서 받는다. models 볼륨 241 MB, 받는 데 약 24초. api와 worker가 각자 모델을 메모리에 올린다.
**FR20**: 키워드만 20/20, 뜻만 17/20, 합친 것(0.3/0.4/0.5) 20/20, 짧은 검색어 5/5. 기준값 0.40 유지(`backend/tests/eval/RESULTS.md`).

### 남은 것

- 진짜 Claude 호출은 여전히 하지 않았다(S1). 가짜 대본으로만 흐름을 확인했다.
- 2단계 이후 약속(`/api/auth/*`, `/api/audit`, `/api/trash`, 버전, 사용량, 논문, 백업, 관련 자료, 설정)은 서버에 없다.
- 다시 배치의 주성분 분석은 하지 않았다(고정 투영을 그대로 씀).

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

## 단계 12~13 서버: 계정, 변경 로그 API, 휴지통 API (accounts-audit-trash 작업, 2026-11-30)

### 한 것

- 모드: 환경변수 `GA_AUTH_MODE` = `single_owner`(기본) | `accounts`. `accounts` 에서는 `/api/health`, `/api/session`, `/api/setup`, `/api/auth/*` 말고 모든 `/api` 요청이 로그인 상태가 없으면 401 `auth.required`(계약의 오류 모양). `current_actor` 는 그 요청의 로그인 계정이 된다. 문지기는 `guard.py` 가 아니라 새 파일 `http/auth_gate.py` 에 있다.
- 최초 설정: api 가 켜질 때 소유자가 `setup_pending` 이면 코드를 만들어 로그에 한 줄 찍고 SHA-256 지문만 `app_settings` 에 둔다. `POST /api/setup` 은 상수 시간 비교 뒤 같은 줄에 비밀번호(Argon2id)를 넣고 `approved` 로 바꾸고 지문을 지우고 로그인시킨다.
- 가입·승인·로그인·로그아웃: ID 규칙, 비밀번호 8자 이상, 삭제된 ID 포함 `auth.id_taken`, 대기 20건 제한, 거절된 ID 재요청은 같은 줄, 팀원 5회 실패 5분 잠금, 소유자는 실패마다 지연(2·4·8·16·30초), `auth.pending/rejected/bad_credentials/locked`. 로그인 상태는 무작위 값을 HttpOnly·SameSite=Lax 쿠키로 주고 지문만 새 `sessions` 표에 둔다(마지막 사용 뒤 24시간, 쓸 때마다 밀림, 거절·로그아웃 때 그 계정의 것 전부 삭제).
- 권한: `domain/permissions.py` 표 하나. 관리 주소와 완전 삭제만 소유자. 올린 사람은 실제 계정으로 기록된다.
- 변경 로그 `GET /api/audit`(`actor`, `login_id`, `action`, `document_id`, 커서, 최근 순), 계정 사건 5종 기록. 고치거나 지우는 주소는 없고 DB 트리거도 그대로다.
- 휴지통 `GET /api/trash`, `POST /api/trash/{id}/restore`(카테고리가 합쳐졌거나 지워졌으면 합친 곳, 가까운 위 카테고리, 미분류 순서로 옮기고 응답의 `restore_detail` 에 적는다. `reindex`(all) 작업을 다시 넣는다), `DELETE /api/trash/{id}`(소유자만, 원본 파일 삭제, 변경 로그에는 제목이 남는다).
- `GET /api/documents?category_id=&include_descendants=true`.
- 마이그레이션 `0010_sessions`(down_revision `0001`).

### 확인한 것

`GA_LANE=accounts scripts/test.sh unit`(459 통과), `lint`(4 계약 모두 유지), `integration`(78 통과: 저장소, 마이그레이션, PostgreSQL 위 accounts 모드 앱 전체). 가짜 저장소 위의 앱 전체 시험은 두 모드 모두 한다(single_owner 가 이전과 같게 동작하는지 포함).

### 남은 것 / 알아 둘 것

- 화면과 진짜 서버를 이어서 눈으로 확인하지는 않았다(`docker compose up` 을 하지 않았다).
- 계정 정지·삭제·비밀번호 변경/초기화(FR56~58), 변경 로그의 기간 필터는 범위 밖이라 넣지 않았다.
- 복구할 때 카테고리가 바뀌어도 버전 기록은 새로 쌓지 않는다.

## 버전 되돌리기·논문 주소·관련 자료·백업 (feature/versions-papers-related-backup, 2026-11-30)

### 한 것

- 버전(FR71): `GET /api/documents/{id}/versions`, `.../versions/{no}`, `POST .../restore`. 되돌리기는 편집과 같은 길(현재 상태를 새 버전으로 저장, `row_version` +1, 변경 로그 `document.version_restored`, `reindex`)로 쓰고, 스냅샷에 본문이 있으면 본문도 되돌린다. 잠금은 스냅샷의 값으로(스냅샷에 `locks`가 없는 옛 버전은 그대로 둔다). 카테고리가 사라졌으면 "미분류"로 두고 응답의 `restore_notes`와 변경 로그에 `version.category_missing`을 남긴다. 편집 경로(`DocumentService.patch`)가 스냅샷에 `locks`를 넣도록 바뀌었다.
- 논문(FR80~82, NFR11): `POST /api/papers` -> `paper_fetch`(변환 줄). 주소 규칙(arXiv·DOI·소개 페이지 메타 태그)은 `domain/paper_ids.py`, 응답 읽기는 `domain/paper_records.py`. 조회 순서 arXiv, OpenAlex, Semantic Scholar. 이메일·계정 이름 없이 `galaxy-archive/0.1`. 모든 요청은 `SafeWebFetcher.fetch_resource`(공개 주소 검사, 넘겨주기 검사, 100MB)를 지난다. 공개본이 없으면 `paper.no_open_access`, 못 찾으면 `paper.not_found`. 같은 PDF가 이미 있으면 기존 자료에 논문 정보를 붙이고 자리 표시 자료는 지운다. `papers` 표(`0010_papers`), `DocumentDetail.paper`.
- 관련 자료(FR33): `GET /api/documents/{id}/related`. 코사인 0.55 이상인 쌍을 양쪽에 보여 준다(기준 점수는 어림값).
- 백업(FR73): `POST/GET /api/admin/backups`(소유자 전용), `backup` 작업이 `db.pgdump`, `manifest.json`, `originals/`만 `backups` 볼륨의 `.tar.gz`로 만든다. 복원은 `python -m app.adapters.inbound.cli restore <묶음>`(경고·확인·변경 로그 `backup.restored`).

### 확인한 것

단위 464개, 통합 78개(백업 왕복 포함), 의존 방향 검사 통과. 실제 arXiv·OpenAlex·Semantic Scholar 응답으로는 확인하지 못했다(시험의 응답은 공개 문서를 보고 손으로 쓴 것이다).

### 남은 것

- 합칠 때 마이그레이션 머리가 둘 이상이 되므로 병합 마이그레이션이 필요하다.
- 복원 중에는 worker 를 멈춰야 한다(명령이 안내한다).

## 화면 3차 (feature/frontend-step3)

### 한 것

- 계약 보충 반영: 계정 상태 6가지(approved="사용 중", suspended="정지됨"), 최초 설정 뒤 자동 로그인과 `setup_owner_login_id`, 변경 로그의 `actor`/`login_id`, 카테고리의 `include_descendants` 토글, 401 `auth.required` 때 새로 고침 없이 로그인 화면으로.
- 은하: 2D 원 채우기 보기(직접 만든 결정적 배치, d3 없음), 3D/2D 전환과 선택 기억, 첫 화면은 분류된 별만 맞춤, "처리 중 N개" 표시.
- 자료 보기: 버전 칸(목록, 견주기, 되돌리기), 논문 정보 묶음, 관련 자료. `/changes`: AI 변경 묶음 되돌리기.
- 홈: "논문 주소" 탭. 팀 페이지: AI 사용량, 한도 설정, 백업. 사이드바: 팀원의 남은 AI 양.
- 가짜 서버가 위 계약을 모두 따른다. 새 오류 코드 문구는 한국어·영어 모두 넣었다.

### 확인한 것

컨테이너에서 `GA_LANE=fe3` 이미지로 전체 시험(33개 파일, 291개 통과), `npx tsc --noEmit`, `npm run build` 를 돌렸다. 브라우저에서 눈으로 본 것은 없다(시간 부족).

### 남은 것 / 알아 둘 것

- 진짜 서버와 연결해 보지 못했다. 버전의 `fields` 값 이름(title, summary, keywords, category, body)과 논문 PDF를 "그 논문에 붙이는" 요청은 계약에 없어 화면이 정했다(PDF는 일반 업로드로 새 자료가 된다).
- 2D 보기는 SVG라 별이 수만 개이면 느릴 수 있다(화면 밖과 너무 작은 점은 그리지 않는다).


## 토큰 한도와 다단계 카테고리 (feature/quotas-multilevel)

### 한 것

- 한도(AI03~AI07): `app_settings` 네 키(`member_ai_enabled`, `member_daily_tokens`, `team_daily_tokens`, `per_request_tokens`), `GET/PATCH /api/admin/settings`(소유자만, 검사, `settings.changed` 로그에 바꾸기 전·후), `GET /api/usage`(나, 소유자에게는 팀과 사람별 오늘·이번 주). 하루는 한국 시간 자정, 주는 월요일 00:00 시작. 시계는 조립 상자의 `clock`으로 바꿔 끼운다.
- 적용: 팀원의 정리 작업은 실행 전에 한도·팀 합계·꺼짐을 보고, 막히면 횟수에 세지 않고 다음 자정까지 `waiting_quota`, 자료는 `waiting_ai` + `ai.quota`/`ai.member_disabled`. 자정이 지나면 예약 일(`quota_jobs.py`)이, 팀원 AI를 다시 켜거나 한도를 바꾸면 설정 저장이 바로 풀어 준다. 답변 요청은 429 `ai.quota_exceeded` / 403 `ai.member_disabled`. 요청 한 번이 크면 팀원 것만 본문을 잘라 맞추고 "일부만 요약"을 켠다. 소유자는 막지 않는다. 소유자가 팀원 자료를 다시 정리하면 소유자 사용량이고 기록에 "대신 처리"(`on_behalf_of` = 올린 사람)가 남는다. `GET /api/status`는 팀원에게 `ai.member_disabled`/`ai.quota`를 알린다.
- 사용량은 요청한 사람 몫이다(올린 사람, 묻는 사람, 점검은 소유자). 센 값은 보낸 글 + 받은 글이고 시각은 시계에서 온다.
- 다단계 카테고리(FR12): 분석 답의 경로를 위에서부터 따라가며(대소문자·모든 공백 무시) 있는 노드는 쓰고 없는 노드는 `is_new`로 만든다. 깊이 설정 `category_max_depth`(기본 4, 1~4로 자른다), 부모 색 상속, 중심은 부모 가까이(`domain/category_path.child_center`)에 한 번 저장. 분류 이유(FR13)는 문서 글을 20자 이상 그대로 옮긴 것이면 비운다. 점검(FR17)에 `split` 추가(20건 초과, 잠긴 자료 제외, 별 그대로, 한 묶음).
- 새 파일 위주: `domain/quota.py`, `domain/category_path.py`, `application/quota/service.py`, `ports/usage.py`, `postgres/usage.py`, `http/quotas.py`, `worker/quota_jobs.py`. 마이그레이션은 없다(표에 칸이 이미 있다).

### 확인한 것

단위 754개, 통합 119개(저장소, accounts 모드 앱 전체: 팀원이 한도까지 올리고 다음 자료가 `ai.quota`로 기다리다 한국 시간 자정 뒤에 처리됨, 소유자가 팀원 AI를 끄면 답변 403, 대신 처리, 나누기), 의존 방향 검사 통과, fr20 hit@5 20/20.

### 남은 것 / 알아 둘 것

- "다시 배치"(`relayout`)는 여전히 모든 카테고리를 한 줄 나선에 다시 놓아 하위 카테고리가 부모 곁에 있지 않게 된다(화면에서 누른 때만). 계층을 따르는 다시 배치는 하지 않았다.
- 한도 숫자는 임시값(PRD §12). 실제 구독 한도 응답(AI06)은 기존 처리를 그대로 쓴다.

### AI 작업 묶음 되돌리기 (FR72, versions-papers-related-backup 레인 추가)

- `GET /api/change-sets`(AI 묶음만, 최근 순, 종류·시각·행위자·요약 코드·항목 수·`reverted_at`), `POST /api/change-sets/{id}/revert`(204, 두 번째는 409 `change_set.already_reverted`). 규칙은 `domain/change_sets.py`: 지금 값이 AI가 쓴 값이고 잠기지 않았을 때만 `change_items`의 이전 값으로 되돌리고(자료의 제목·요약·핵심 단어·카테고리·이유, 카테고리 이름 바꾸기·합치기 풀기), 그사이 사람이 고치거나 잠근 칸은 건너뛴다(변경 로그 `skipped`에 이유). 한 트랜잭션 안에서 자료 버전 쌓기, `row_version` +1, 새 묶음(`kind=revert`)과 `change_set.reverted` 기록, 바뀐 자료의 `reindex(meta)`를 한다. AI가 새로 만든 카테고리는 지우지 않는다(`kept`).
- AI 정리가 쌓는 버전 스냅샷은 `domain.versions.snapshot_of` 로 만들어 잠금을 담는다(본문 칸은 넣지 않는다).
- 시험: 단위 849, 통합 127(`test_change_sets_pg.py` 포함), lint, fr20 통과.

## 서버와 화면 맞추기 (fix/contract-alignment)

### 한 것

- 두 쪽의 코드를 엔드포인트마다 읽어 견주고(요청 모양, 읽는 응답 필드), 어긋난 곳은 화면 쪽(형식·가짜 서버·화면·문구·시험)을 고쳤다. 서버가 계약에서 벗어난 곳은 없어 서버 코드는 바꾸지 않았고, 두 쪽이 이미 같게 하던 것은 `docs/API_CONTRACT.md`에 적었다. 표는 보고서에 있다.
- 계약 시험: `backend/tests/integration/test_contract_fixtures.py`가 진짜 앱 + PostgreSQL + 가짜 Embedder + 대본 가짜 claude로 한 순서를 돌며 `frontend/tests/fixtures/server/*.json`(84개)을 만든다(`scripts/test.sh record-fixtures`). 평소에는 파일과 응답 모양을 견줘 서버가 몰래 바뀌면 실패한다. `frontend/tests/server-fixtures.test.tsx`가 같은 파일을 진짜 `httpApi`와 주요 화면에 먹인다.
- 상태 확인: `GET /api/status`는 `StatusPoller` 하나(4초, 구독자가 몇이든 한 번, 숨은 탭에서는 쉼). `usePolling`도 숨은 탭에서 쉬고 앞 호출이 끝나기 전에는 건너뛴다.
- 검색 잡음: 뜻 검색 일반 규칙 셋과 fr20의 "관계없는 검색어" 지표. 값과 이유는 `backend/tests/eval/RESULTS.md`.
- 진짜 스택(`docker compose -p ga-align`, 포트 8013)에서 두 모드를 모두 돌려 보고 지웠다.

### 확인한 것

단위 859, 통합 129(계약 시험 2개 포함), lint, fr20(진짜 모델 포함 hit@5 20/20), 화면 시험, `npx tsc --noEmit`. 진짜 스택 한 바퀴(single_owner 21단계, accounts 20단계)와 브라우저로 홈·검색·자료(버전 칸)·카테고리·변경 이력·휴지통·팀 화면.

### 남은 것 / 알아 둘 것

- `GET /api/usage`, `GET/PATCH /api/admin/settings`, 사용량 한도, 다단계 카테고리는 다른 작업(feature/quotas-multilevel)이 서버를 만든다. 이 브랜치의 서버에는 아직 없어 팀 화면의 "AI 사용량"·한도 칸은 "없는 주소입니다."로 보인다(합치면 사라진다). 이 작업의 화면은 계약 문서 모양을 그대로 따른다. 계약 시험의 fixtures에도 두 주소는 없다(합친 뒤 `record-fixtures`를 다시 돌려 더한다).
- 계약 시험의 카테고리는 한 단계뿐이다(서버가 아직 다단계를 받지 않는다).
- AI(Claude)를 쓰지 않은 스택이라 AI 정리 결과(요약·분류·변경 묶음)는 진짜 스택에서 보지 못했다. 계약 시험의 가짜 `claude`로만 확인했다.
- 키워드 검색의 낱말 일부 일치("교착 상태"의 "상태" 등)는 그대로 결과에 붙는다(뜻 검색 잡음과 별개).

## 실제 Claude 출력 고정과 답변 근거 검사 (2026-12-01)

- 실제 출력 다섯 개(`s1_*.json`)를 저장소에 넣고 `test_claude_real_outputs.py`로 운영과 같은 길(ClaudeCliRunner.run)에 먹인다: schema·text_json 성공, 잘못된 토큰은 로그인 실패(한도·일시 오류 아님, 오류 글에 토큰 없음).
- 토큰 규칙을 정했다(코드는 이미 그렇게 읽고 있었다): 센 토큰 = input + cache_creation + cache_read(보낸 쪽, 한 번씩) + output(받은 쪽). 도구를 켜 두면 캐시 생성 약 2만 1천 토큰이 붙으므로 운영은 `--tools ""`. `output.py` 머리글과 fixtures README에 적었다.
- 실제와 달랐던 가정: schema의 `result`는 빈 글자가 아니라 JSON 글자, text_json은 울타리 없음. 한도·과부하 문구는 아직 확인 못 했다.
- 답변이 문서에 없는 설명을 덧붙이지 못하게 했다(BUGFIX_LOG 참고): 지침 강화 + `domain/grounding.py` 값싼 검사.

## Yggdrasil Diff 화면 (feature/yggdrasil-frontend)

### 한 것

- `/yggdrasil` 화면(사이드바·명령 팔레트, 필요할 때만 불러옴): 2D 캔버스 나무(뿌리와 동심원 바닥, 줄기, 카테고리 큰 가지와 이름, 자료 가지, 변경 마디), git log 같은 변경 목록(거르기·더 보기·키보드), 오른쪽 차이 칸(한 줄/나란히 보기, 접힌 줄, 되돌리기, 원본 받기), 저장 공간 카드, `?doc=&commit=` 링크, `?demo=200` 성능 시험.
- 자료 보기에 "새 버전 올리기"와 이 자료 가지로 가는 링크, 코드 자료의 고정폭·줄 번호 본문, 홈 끌어다 놓기 문구에 코드 파일 안내.
- 가짜 서버(`FakeApi`)가 여섯 요청을 계약대로 낸다(커밋은 자료를 만들고 고칠 때마다 쌓고, 차이와 저장 크기는 저장된 버전에서 계산). 서버 쪽은 건드리지 않았다.
- 배치 규칙: 큰 가지는 카테고리 번호 순의 같은 폭 부채꼴 칸 가운데, 자료 가지는 자료 번호 해시와 황금비 수열로 칸 안에 놓고 일정한 휘어짐의 호라 마디는 항상 같은 거리에 있다. 변경이 늘면 끝에 마디만 붙고 새 자료는 기존 가지를 움직이지 않는다(카테고리가 새로 생기면 칸이 다시 나뉜다).

### 확인한 것

- `scripts/test.sh frontend`, `npx tsc --noEmit`, `npm run build`(가짜 서버 모드)를 컨테이너에서 돌렸다. 브라우저에서 `/yggdrasil`을 열어 나무·뿌리·고리·이름표·목록·차이 칸을 봤고, `?demo=200`(자료 200, 마디 2,930)에서 초당 프레임을 쟀다.

### 남은 것 / 알아 둘 것

- "이 버전으로 되돌리기"는 계약대로 커밋의 `version_no`(그 변경 직전 모습)를 쓴다. 그 변경 "이후" 모습으로 되돌리는 값은 계약에 없다.
- 코드 자료인지는 계약에 표시가 없어 제목의 확장자나 본문 첫 줄의 코드 블록 표시로 짐작한다.
- 진짜 서버(feature/yggdrasil-backend)와는 아직 맞춰 보지 않았다.

## Yggdrasil 화면을 최종 서버 약속에 맞춤 (fix/yggdrasil-frontend-align)

### 한 것

- 되돌리기: `Commit.restore_version_no`(그 변경 직후 모습)로 `restoreVersion` 을 부른다. HEAD(null)는 버튼을 숨기고, 확인 창·알림은 커밋 번호 7글자를 보인다(문구는 ko/en 언어 파일).
- `document_language`(커밋)·`language`(트리 자료) 타입 추가. 차이 보기의 고정폭은 제목 확장자·코드 블록 짐작(`looksLikeCode`)을 없애고 `document_language` 로만 정한다.
- 차이 항목 값을 항목별 타입(`YggFieldChange`)으로 바꾸고 `formatValue` 를 맞췄다(category 는 "A › B"/미분류, original 은 "이름 · 크기 · 지문 12글자"/없음, 모르는 항목은 죽지 않음).
- `body.old_total_lines`/`new_total_lines` 로 첫 묶음 앞·묶음 사이·마지막 묶음 뒤의 접힌 줄 수를 센다(`core/diffRows.ts`, 잘린 차이는 마지막 뒤 표시를 생략).
- 오류 코드 5개와 요청 경로·쿼리 이름·`uploadRevision`(200 DocumentDetail)을 시험으로 대조했다(이미 맞아 있었음). 가짜 API·`?demo` 도 같은 모양을 낸다.

### 확인한 것

- `scripts/test.sh frontend`(컨테이너) 전체 통과, `npx tsc --noEmit` 통과.

### 남은 것

- `record-fixtures` 로 실제 서버 응답 fixture 를 다시 기록하고 `server-fixtures` 시험으로 맞춰 보는 일(소유자가 따로 한다).

## Yggdrasil 요청을 "서버 응답 기록 → 화면 테스트" 안전망에 넣음 (test/yggdrasil-contract-fixtures)

### 한 것

- `backend/tests/integration/test_contract_fixtures.py` 의 흐름 맨 뒤에 Yggdrasil 장면을 더했다: 코드 파일(`greet.py`) 올리기 → 사람이 제목·본문 고치기 → 새 버전 올리기(200) → 같은 파일 다시(409 `revision.unchanged`) → 나무·변경 목록(전체/자료별)·차이 4가지(사람 편집, 새 버전, AI 정리, HEAD)·저장 공간·없는 번호(404 `commit.not_found`).
- 새 기록 파일 11개(`ygg_*.json`)와 `_index.json` 에 항목 추가. 평소 모드(모양 검사)가 같은 흐름에서 새 기록도 견준다.
- `frontend/tests/server-fixtures-yggdrasil.test.tsx`: 기록을 진짜 클라이언트(`httpApi`)와 화면에 먹인다(목록의 7글자·`+N −M`, 차이의 `−`/`+` 줄과 "전 → 후", HEAD 에는 되돌리기 없음, 저장 공간 숫자, 409·404 문장).

### 알아 둘 것

- `record-fixtures` 를 main 그대로(내 장면 없이) 돌려도 기존 파일 30여 개의 값이 바뀐다(작업 번호·처리 대기 수 등, 모양은 같음). main 이 기록 뒤로 움직였기 때문이라 이번 커밋에는 넣지 않았다.

## 은하 타임랩스 (feat/galaxy-timelapse, FR119, 2026-12-02)

### 한 것

- 서버: `GET /api/galaxy` 의 별마다 `born_at`(별이 태어난 때)을 준다. Git 이력 가져오기로 들어온 자료는 `change_marks` 의 가장 이른 `authored_at`, 직접 올린 자료는 `created_at`. 모든 자료가 12월 1일 오후에 한꺼번에 저장돼 `created_at` 으로는 자라는 모습이 안 나오기 때문이다(원래 날짜는 2025-09 ~ 2026-12).
- 화면: 3D 은하 아래 버튼 줄에 "타임랩스". 누르면 가장 먼저 태어난 별만 남기고 12초 동안 재생한다. 위쪽 가운데 막대에 재생·멈춤, 날짜 막대, "2026년 10월 · 별 725개", 끄기(✕). 막 태어난 별(전체 기간의 1/24 안)은 밝고 크게. 2D·목록으로 바꾸면 꺼진다.
  - 계산은 `core/timelapse.ts`(three.js 없음). 숨김은 범례의 숨기기 장치(`hiddenMask`)에 "아직 안 태어남"을 합쳐 쓰고, 반짝임은 `HighlightState.freshMask` 를 새로 더했다.
- PRD 에 FR119 추가(1.9), API 약속 문서에 `born_at` 추가, 서버 응답 기록 3개(`galaxy*.json`)에 `born_at` 을 더했다(이 시험 자료에는 Git 날짜가 없어 `created_at` 과 같다).

### 확인한 것

- 서버 단위 1,511개, 폴더 의존 규칙 4개, 통합 186개 통과. 화면 시험 전체와 `tsc --noEmit` 통과.
- 지금 서버(8000)는 건드리지 않았다. 자료를 복사한 두 번째 묶음(`docker compose -p galaxy-timelapse`, 이미지 `galaxy-archive-app:timelapse`, 127.0.0.1:8001, 개인 모드, worker 없음)에 띄워 실제 자료 1,230개로 재생했다: 2025년 10월 별 75개에서 시작해 2026년 10월 무렵 빠르게 늘고 12월에 1,230개로 끝난다. 화면 오류 없음.

### 남은 것

- main 에 합치지 않았다. 합칠지, 8000 에 반영할지는 소유자가 정한다.
- 별에 마우스를 올렸을 때 나오는 날짜는 아직 `created_at`(저장한 날)이다.
