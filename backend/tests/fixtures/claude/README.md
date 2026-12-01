# Claude 출력 저장본

테스트는 실제 Claude를 부르지 않고 이 파일들을 가짜 실행기에 넣어 쓴다(설계 §12.3).

## 실제 출력 (`s1_*.json`)

2026-12-01에 `scripts/s1_claude_probe.sh`로 캡처했다. Claude Code CLI 2.1.229, 모델 `claude-sonnet-5`(출력의 `modelUsage` 키).
각 파일은 `_probe`(이름, 방식, 도구 끔 여부, 종료 코드, 걸린 시간, stderr)와 `envelope`(`claude -p --output-format json`이
찍은 JSON)로 되어 있고, 토큰 글자는 들어 있지 않다(`sk-ant` 검색으로 확인, 테스트도 확인한다).
한글 값은 캡처할 때 글자가 깨져 `����`로 저장됐다(구조 확인에는 지장 없음).
읽는 테스트: `backend/tests/unit/adapters/test_claude_real_outputs.py`.

| 파일 | 상황 | 센 토큰(보낸 + 받은) |
|---|---|---|
| `s1_schema_tools_off.json` | schema 방식, `--tools ""` | 660 + 124 = 784 |
| `s1_schema_tools_default.json` | schema 방식, 도구 그대로 | (2 + 21648) + 74 = 21724 |
| `s1_text_json_tools_off.json` | text_json 방식, `--tools ""` | 257 + 17 = 274 |
| `s1_text_json_tools_default.json` | text_json 방식, 도구 그대로 | (2 + 21599) + 17 = 21618 |
| `s1_login_error_invalid_token.json` | 잘못된 토큰: 종료 코드 1, `is_error: true`, `result` "Failed to authenticate. API Error: 401 ..." | 0 |

실제 출력으로 확인한 것:
- schema 방식 성공: `structured_output`에 값, `result`에는 같은 값의 JSON 글자(비어 있지 않다. 가정은 빈 글자였다).
- text_json 방식 성공: `result`가 ```json 울타리 없는 JSON 글자다(가정은 울타리 포함). 어댑터는 둘 다 읽는다.
- 도구를 켜 두면 호출마다 캐시 생성 토큰이 약 2만 1천 개 붙는다 -> 운영은 `--tools ""`를 쓴다.
- 잘못된 토큰의 `subtype`은 "success"이고 `is_error`만 true다. 로그인 실패로 나뉘고(한도·일시 오류 아님) 사용량은 0이다.
- 성공해도 stderr에 "configuration file not found" 안내가 올 수 있다(무시한다).

센 토큰 규칙은 `output.py` 머리글에 있다: 보낸 쪽(input + cache_creation + cache_read) + 받은 쪽(output).

다시 캡처하기: `.env`에 토큰을 넣고 `docker compose build`를 한 번 한 뒤, Git Bash에서 저장소 뿌리에서
`scripts/s1_claude_probe.sh`. 같은 이름의 `s1_*.json`을 덮어쓴다(토큰 글자는 가린다). 구독 사용량을 조금 쓴다.

## 아직 "가정"인 것 (`assumed_*`)

실제로는 보지 못한 상황이라 지어낸 모양을 그대로 둔다. 모든 파일에 `"_assumed"` 칸이 있다.
오류 문구는 실제와 다를 수 있으니, 실제로 한도에 걸리거나 과부하를 만나면 그 출력으로 바꾼다.

| 파일 | 가정한 상황 | 상태 |
|---|---|---|
| `assumed_schema_success.json` | schema 성공 | 실제와 달라 `result`를 JSON 글자로 고쳤다. 나머지(사용량 칸)는 실제와 같은 모양 |
| `assumed_text_json_success.json` | text_json 성공, 울타리 포함 | 실제는 울타리 없음. 울타리 읽기 시험용으로 남김 |
| `assumed_schema_missing_structured_output.json` | `structured_output` 없이 글자만 | 확인 못 함(보관) |
| `assumed_no_usage.json` | 사용량 칸 없음(글자 수로 어림) | 확인 못 함(보관) |
| `assumed_quota_error.json`, `assumed_quota_error_no_time.json` | 구독 한도 | **확인 못 함**: 한도 문구와 시각 모양은 가정 |
| `assumed_overloaded_error.json` | Claude 쪽 과부하(529) | **확인 못 함**: 가정 |
| `assumed_login_error.json` | 로그인 오류("Invalid API key · Please run /login") | 실제 문구는 위 `s1_login_error_invalid_token.json`. 다른 로그인 문구용으로 보관 |
| `assumed_broken_output.txt` | JSON이 아닌 출력 | 확인 못 함(보관) |
