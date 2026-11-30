# 버그 수정 기록

코드 리뷰나 테스트에서 찾은 버그를 고칠 때마다 **증상 · 원인 · 수정 · 검증**을 적는다. 새 기록은 위에 쌓는다.

## 기록 양식

### YYYY-MM-DD 한 줄 제목

- **증상**: 화면에서 또는 테스트에서 무엇이 어떻게 보였나
- **원인**: 왜 그랬나
- **수정**: 무엇을 어떻게 고쳤나 (커밋 해시)
- **검증**: 어떤 테스트·명령으로 고쳐진 것을 확인했나

---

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

