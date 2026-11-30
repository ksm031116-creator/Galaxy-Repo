#!/usr/bin/env bash
# 테스트·실행 명령 모음. Git Bash 에서 실행한다. 모두 컨테이너 안에서 돈다.
#   scripts/test.sh unit          백엔드 단위 테스트
#   scripts/test.sh integration   백엔드 통합 테스트 (db 컨테이너를 켠다)
#   scripts/test.sh lint          폴더 의존 방향 검사 (import-linter)
#   scripts/test.sh frontend      화면 테스트
#   scripts/test.sh record-fixtures  서버 응답을 frontend/tests/fixtures/server 에 다시 기록한다
#   scripts/test.sh fr20          검색 품질 채점(합성 자료 100건, hit@5)
#   scripts/test.sh all           위 네 가지를 차례로
#   scripts/test.sh build-test    테스트용 이미지를 다시 만든다 (requirements 가 바뀐 뒤)
# 소스 폴더는 읽기 전용으로 연결한다(이미지를 다시 만들지 않는다).
set -euo pipefail
export PATH="/c/Program Files/Docker/Docker/resources/bin:$PATH" MSYS_NO_PATHCONV=1
cd "$(dirname "$0")/.."
ROOT="$(pwd -W 2>/dev/null || pwd)"
# 여러 작업을 동시에 할 때 이미지가 섞이지 않게, GA_LANE 을 주면 이미지 이름 뒤에 붙인다.
TEST_IMAGE=galaxy-archive-test${GA_LANE:+-$GA_LANE}
FRONT_IMAGE=galaxy-archive-frontend-deps${GA_LANE:+-$GA_LANE}
NETWORK=galaxy-archive_default

ensure_image() { docker image inspect "$1" >/dev/null 2>&1 || build_"$2"; }
build_test() { docker build -q --target test -t "$TEST_IMAGE" . >/dev/null; }
build_front() { docker build -q --target frontend-deps -t "$FRONT_IMAGE" . >/dev/null; }


case "${1:-}" in
  build-test) build_test; build_front ;;
  unit)
    ensure_image "$TEST_IMAGE" test
    docker run --rm -v "$ROOT:/repo:ro" -w /repo/backend "$TEST_IMAGE" \
      python -m pytest tests/unit -q ;;
  lint)
    ensure_image "$TEST_IMAGE" test
    docker run --rm -v "$ROOT:/repo:ro" -w /repo -e PYTHONPATH=/repo/backend "$TEST_IMAGE" \
      lint-imports --no-cache .importlinter ;;
  integration)
    ensure_image "$TEST_IMAGE" test
    docker compose up -d --wait db
    docker run --rm --network "$NETWORK" -v "$ROOT:/repo:ro" -w /repo/backend \
      -e TEST_ADMIN_DATABASE_URL="postgresql://${POSTGRES_USER:-galaxy}:${POSTGRES_PASSWORD:-galaxy-local}@db:5432/postgres" \
      "$TEST_IMAGE" python -m pytest tests/integration -q ;;
  record-fixtures)
    ensure_image "$TEST_IMAGE" test
    docker compose up -d --wait db
    mkdir -p frontend/tests/fixtures/server
    docker run --rm --network "$NETWORK" -v "$ROOT:/repo:ro" -v "$ROOT/frontend/tests/fixtures/server:/out" -w /repo/backend       -e GA_RECORD_FIXTURES=/out       -e TEST_ADMIN_DATABASE_URL="postgresql://${POSTGRES_USER:-galaxy}:${POSTGRES_PASSWORD:-galaxy-local}@db:5432/postgres"       "$TEST_IMAGE" python -m pytest tests/integration/test_contract_fixtures.py -q ;;
  fr20)
    ensure_image "$TEST_IMAGE" test
    docker compose up -d --wait db
    # 진짜 뜻 검색 모델 볼륨(서비스가 내려받아 둔 것)이 있으면 읽기 전용으로 붙여 "뜻 검색 포함" 결과도 잰다
    MODEL_ARGS=()
    if docker volume inspect "${GA_MODELS_VOLUME:-galaxy-archive_models}" >/dev/null 2>&1; then
      MODEL_ARGS=(-v "${GA_MODELS_VOLUME:-galaxy-archive_models}:/models:ro" -e GA_EVAL_MODELS_DIR=/models)
    fi
    docker run --rm --network "$NETWORK" -v "$ROOT:/repo:ro" -w /repo/backend "${MODEL_ARGS[@]}" \
      -e TEST_ADMIN_DATABASE_URL="postgresql://${POSTGRES_USER:-galaxy}:${POSTGRES_PASSWORD:-galaxy-local}@db:5432/postgres" \
      "$TEST_IMAGE" python -m tests.eval.run_eval ;;
  frontend)
    ensure_image "$FRONT_IMAGE" front
    docker run --rm -v "$ROOT:/repo:ro" "$FRONT_IMAGE" sh -c \
      'mkdir /tmp/w && cp -r /repo/frontend/. /tmp/w/ && ln -s /app/node_modules /tmp/w/node_modules && cd /tmp/w && npm test --silent' ;;
  all)
    "$0" unit; "$0" lint; "$0" integration; "$0" frontend ;;
  *)
    sed -n '2,11p' "$0"; exit 1 ;;
esac
