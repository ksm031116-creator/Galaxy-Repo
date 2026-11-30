# Claude 출력 저장본

테스트는 실제 Claude를 부르지 않고 이 파일들을 가짜 실행기에 넣어 쓴다(설계 §12.3).

## 지금 있는 것은 모두 "가정"이다

`assumed_*` 파일은 **실제 출력이 아니다.** 2026-11-30에 토큰이 없어 S1을 하지 못했으므로,
공개 문서와 이전 버전에서 알려진 모양을 보고 지어낸 것이다. 모든 파일에 `"_assumed"` 칸을 넣어 표시했다.

| 파일 | 가정한 상황 |
|---|---|
| `assumed_schema_success.json` | `--json-schema` 모드 성공. 답은 `structured_output`, 사용량은 `usage` |
| `assumed_text_json_success.json` | `text_json` 모드 성공. 답은 `result` 글자(```json 울타리 포함) |
| `assumed_schema_missing_structured_output.json` | 도구를 끈 탓에 `structured_output`이 오지 않고 글자만 온 경우 |
| `assumed_no_usage.json` | 사용량 칸이 없는 경우(글자 수로 어림) |
| `assumed_quota_error.json` | 구독 한도(`usage limit reached|<유닉스 시각>`) |
| `assumed_quota_error_no_time.json` | 구독 한도, 풀리는 시각을 뽑을 수 없음 |
| `assumed_overloaded_error.json` | Claude 쪽 과부하(529) |
| `assumed_login_error.json` | 로그인 토큰 오류 |
| `assumed_broken_output.txt` | JSON이 아닌 출력 |

## S1을 한 뒤

`scripts/s1_claude_probe.sh` 가 실제 출력을 `s1_*.json`으로 이 폴더에 저장한다(토큰 글자는 가림).
그 모양을 보고 `assumed_*`와 다르면 `backend/app/adapters/outbound/claude/output.py`의 읽기 규칙과
이 파일들을 고친다. 어댑터는 칸이 빠져도 죽지 않게 만들어 두었다.
