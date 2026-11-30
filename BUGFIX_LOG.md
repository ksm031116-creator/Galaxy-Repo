# 버그 수정 기록

코드 리뷰나 테스트에서 찾은 버그를 고칠 때마다 **증상 · 원인 · 수정 · 검증**을 적는다. 새 기록은 위에 쌓는다.

## 기록 양식

### YYYY-MM-DD 한 줄 제목

- **증상**: 화면에서 또는 테스트에서 무엇이 어떻게 보였나
- **원인**: 왜 그랬나
- **수정**: 무엇을 어떻게 고쳤나 (커밋 해시)
- **검증**: 어떤 테스트·명령으로 고쳐진 것을 확인했나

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

