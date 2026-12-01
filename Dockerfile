# syntax=docker/dockerfile:1
# Galaxy Repo app 이미지: 화면 빌드 -> Python 실행 환경(+Node, Claude Code, kordoc).
# api 와 worker 가 이 이미지 하나를 쓴다. 시작 명령만 다르다.

# --- 화면: 의존 패키지 (화면 테스트도 이 단계를 쓴다) ---
FROM node:22-bookworm-slim AS frontend-deps
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

# --- 화면: 빌드 ---
FROM frontend-deps AS frontend-build
COPY frontend/ ./
RUN npm run build

# --- Node 도구: Claude Code CLI 와 kordoc ---
# 설치 방법: npm 전역 설치, 버전 고정. 자동 업데이트는 실행 때 DISABLE_AUTOUPDATER=1 로 끈다.
FROM node:22-bookworm-slim AS node-tools
RUN npm install -g @anthropic-ai/claude-code@2.1.229 kordoc@4.25.34 \
 && npm cache clean --force

# --- 바탕: Python + Node 도구 + 파이썬 패키지 (코드는 아직 없다) ---
FROM python:3.13-slim-bookworm AS base
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app/backend \
    DISABLE_AUTOUPDATER=1 HOME=/home/app
COPY --from=node-tools /usr/local/bin/node /usr/local/bin/node
COPY --from=node-tools /usr/local/lib/node_modules /usr/local/lib/node_modules
# 백업·복원용 pg_dump / pg_restore: 데이터베이스(PostgreSQL 17)와 같은 버전이어야 한다(FR73).
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl gnupg \
 && curl -fsSL https://www.postgresql.org/media/keys/ACCC4CF8.asc | gpg --dearmor -o /usr/share/keyrings/pgdg.gpg \
 && echo "deb [signed-by=/usr/share/keyrings/pgdg.gpg] https://apt.postgresql.org/pub/repos/apt bookworm-pgdg main" > /etc/apt/sources.list.d/pgdg.list \
 && apt-get update && apt-get install -y --no-install-recommends postgresql-client-17 \
 && apt-get purge -y curl gnupg && apt-get autoremove -y && rm -rf /var/lib/apt/lists/*
RUN ln -s ../lib/node_modules/@anthropic-ai/claude-code/bin/claude.exe /usr/local/bin/claude \
 && ln -s ../lib/node_modules/kordoc/dist/cli.js /usr/local/bin/kordoc \
 && useradd --create-home --uid 1000 app \
 && mkdir -p /data/originals /data/models /data/backups /home/app/.claude \
 && chown -R app:app /data /home/app
WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
USER app

# --- 테스트용: 개발 도구를 더한 이미지. 코드는 읽기 전용으로 연결해서 돌린다 ---
FROM base AS test
USER root
COPY backend/requirements-dev.txt ./
RUN pip install --no-cache-dir -r requirements-dev.txt
USER app

# --- 실행용: 코드와 빌드된 화면을 복사해 넣는다 (마지막 단계 = 기본) ---
FROM base AS runtime
COPY backend/ /app/backend/
COPY --from=frontend-build /app/dist /app/frontend_dist
ENV FRONTEND_DIST=/app/frontend_dist ORIGINALS_DIR=/data/originals MODELS_DIR=/data/models
CMD ["python", "-m", "app.adapters.inbound.http"]
