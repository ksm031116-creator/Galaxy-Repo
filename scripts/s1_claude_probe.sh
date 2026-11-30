#!/usr/bin/env bash
# S1 확인 실험: worker 컨테이너 안에서 진짜 Claude를 아주 작게 다섯 번 부르고 출력 모양을 저장한다.
#
# 준비: .env 에 CLAUDE_CODE_OAUTH_TOKEN 을 넣고 `docker compose build` 를 한 번 한다.
# 실행: Git Bash 에서 저장소 뿌리로 와서  scripts/s1_claude_probe.sh
#
# 하는 일 (작은 질문 하나, 답은 {"ok": true, "word": "..."} 모양):
#   1) schema 방식 + --tools ""         2) schema 방식, --tools 없음
#   3) text_json 방식 + --tools ""      4) text_json 방식, --tools 없음
#   5) 일부러 틀린 토큰으로 한 번(로그인 실패 글의 모양. 사용량을 쓰지 않는다)
# 결과: backend/tests/fixtures/claude/s1_*.json (토큰 글자는 가림). 화면에는 비밀이 아닌 칸만 찍는다.
# 이 스크립트는 .env 를 읽지 않는다. 토큰은 compose 가 worker 환경에 넣어 준다.
set -euo pipefail
export PATH="/c/Program Files/Docker/Docker/resources/bin:$PATH" MSYS_NO_PATHCONV=1
cd "$(dirname "$0")/.."
ROOT="$(pwd -W 2>/dev/null || pwd)"
OUT="$ROOT/backend/tests/fixtures/claude"

docker compose run --rm --no-deps -T -v "$OUT:/out" worker python - <<'PY'
import json, os, re, subprocess, tempfile, time

TOKEN = os.environ.get("CLAUDE_CODE_OAUTH_TOKEN", "")
if not TOKEN:
    raise SystemExit("CLAUDE_CODE_OAUTH_TOKEN 이 worker 환경에 없습니다. .env 를 확인하세요(값은 출력하지 않습니다).")
SCHEMA = {"type": "object", "properties": {"ok": {"type": "boolean"}, "word": {"type": "string"}},
          "required": ["ok", "word"], "additionalProperties": False}
SYSTEM = "You are a test. Reply with ok=true and word set to the Korean word given in the input."
INPUT = "단어: 은하"

def redact(text):
    text = text.replace(TOKEN, "[REDACTED]") if TOKEN else text
    return re.sub(r"sk-ant-[A-Za-z0-9_\-]+", "[REDACTED]", text)

def call(name, mode, tools_off, token):
    argv = ["claude", "-p", "--output-format", "json"]
    system = SYSTEM
    if mode == "schema":
        argv += ["--json-schema", json.dumps(SCHEMA)]
    else:
        system += "\n\nRespond with exactly one JSON object and nothing else. JSON Schema:\n" + json.dumps(SCHEMA)
    if tools_off:
        argv += ["--tools", ""]
    argv += ["--system-prompt", system, "--model", os.environ.get("S1_MODEL", "sonnet"), "--effort", "low",
             "--safe-mode", "--no-session-persistence", "--disable-slash-commands", "--strict-mcp-config"]
    env = {"PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"), "HOME": os.environ.get("HOME", "/home/app"),
           "CLAUDE_CODE_OAUTH_TOKEN": token, "DISABLE_AUTOUPDATER": "1"}
    with tempfile.TemporaryDirectory() as cwd:
        started = time.monotonic()
        try:
            p = subprocess.run(argv, input=INPUT, capture_output=True, text=True, env=env, cwd=cwd, timeout=120)
            rc, out, err = p.returncode, p.stdout, p.stderr
        except subprocess.TimeoutExpired:
            rc, out, err = None, "", "TIMEOUT"
        took = int((time.monotonic() - started) * 1000)
    raw = {"_probe": {"name": name, "mode": mode, "tools_off": tools_off, "returncode": rc, "elapsed_ms": took,
                      "stderr": redact(err)[:4000]}}
    try:
        raw["envelope"] = json.loads(out)
    except json.JSONDecodeError:
        raw["stdout_text"] = redact(out)[:4000]
    text = redact(json.dumps(raw, ensure_ascii=False, indent=2))
    with open(f"/out/s1_{name}.json", "w", encoding="utf-8") as f:
        f.write(text + "\n")
    env_ = raw.get("envelope") if isinstance(raw.get("envelope"), dict) else {}
    usage = env_.get("usage") if isinstance(env_.get("usage"), dict) else {}
    print(f"[{name}] rc={rc} elapsed_ms={took} keys={sorted(env_)}")
    print(f"   type={env_.get('type')} subtype={env_.get('subtype')} is_error={env_.get('is_error')}"
          f" has_structured_output={'structured_output' in env_} models={list((env_.get('modelUsage') or {}).keys())}")
    print(f"   usage_keys={sorted(usage)} input={usage.get('input_tokens')} output={usage.get('output_tokens')}"
          f" cache_create={usage.get('cache_creation_input_tokens')} cache_read={usage.get('cache_read_input_tokens')}")
    result = env_.get("result")
    print(f"   result_preview={redact(str(result))[:160]!r}")
    if not env_:
        print(f"   stdout_not_json; stderr_preview={redact(err)[:160]!r}")

call("schema_tools_off", "schema", True, TOKEN)
call("schema_tools_default", "schema", False, TOKEN)
call("text_json_tools_off", "text_json", True, TOKEN)
call("text_json_tools_default", "text_json", False, TOKEN)
call("login_error_invalid_token", "schema", True, "sk-ant-oat01-invalid-token-for-s1-probe")
print("saved: backend/tests/fixtures/claude/s1_*.json")
PY
