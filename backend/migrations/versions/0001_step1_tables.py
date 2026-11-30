"""step 1 tables: the 14 tables of design section 4

Revision ID: 0001
Revises:
"""
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

UP = """
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE accounts (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    login_id text NOT NULL UNIQUE,
    password_hash text,
    role text NOT NULL CHECK (role IN ('owner', 'member')),
    status text NOT NULL CHECK (status IN ('setup_pending', 'pending', 'approved', 'rejected', 'suspended', 'deleted')),
    must_change_password boolean NOT NULL DEFAULT false,
    failed_logins integer NOT NULL DEFAULT 0,
    locked_until timestamptz,
    ui_language text NOT NULL DEFAULT 'ko',
    ui_options jsonb NOT NULL DEFAULT '{}',
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX accounts_single_owner ON accounts (role) WHERE role = 'owner';

CREATE TABLE app_settings (
    key text PRIMARY KEY,
    value jsonb NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE categories (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    parent_id bigint REFERENCES categories (id),
    name text NOT NULL,
    description text,
    depth integer NOT NULL DEFAULT 1,
    is_new boolean NOT NULL DEFAULT false,
    created_by_kind text NOT NULL DEFAULT 'ai' CHECK (created_by_kind IN ('user', 'ai', 'system')),
    deleted_at timestamptz,
    merged_into_id bigint REFERENCES categories (id),
    slot_index integer,
    center_x double precision,
    center_y double precision,
    center_z double precision,
    color_index integer,
    created_at timestamptz NOT NULL DEFAULT now()
);
-- 지워지지 않는 미분류 한 줄 (설계 4.2)
INSERT INTO categories (name, description, created_by_kind) VALUES ('미분류', 'uncategorized', 'system');

CREATE TABLE change_sets (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    kind text NOT NULL,
    actor_kind text NOT NULL CHECK (actor_kind IN ('user', 'ai', 'system')),
    requested_by bigint REFERENCES accounts (id),
    job_id bigint,
    summary text,
    reverted_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE change_items (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    change_set_id bigint NOT NULL REFERENCES change_sets (id),
    target_type text NOT NULL,
    target_id bigint NOT NULL,
    field text NOT NULL,
    before jsonb,
    after jsonb
);
CREATE INDEX change_items_set ON change_items (change_set_id);

CREATE TABLE documents (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    kind text NOT NULL CHECK (kind IN ('file', 'url', 'memo', 'paper')),
    original_name text,
    source_url text,
    content_hash text UNIQUE,
    mime text,
    size_bytes bigint,
    title text,
    summary text,
    keywords text[] NOT NULL DEFAULT '{}',
    category_id bigint REFERENCES categories (id),
    category_reason text,
    category_by text CHECK (category_by IN ('ai', 'user')),
    title_locked boolean NOT NULL DEFAULT false,
    summary_locked boolean NOT NULL DEFAULT false,
    category_locked boolean NOT NULL DEFAULT false,
    status text NOT NULL DEFAULT 'queued' CHECK (status IN (
        'queued', 'converting', 'indexing', 'analyzing', 'waiting_ai', 'done', 'convert_failed', 'ai_failed')),
    status_detail text,
    partial_summary boolean NOT NULL DEFAULT false,
    uploaded_by bigint REFERENCES accounts (id),
    row_version integer NOT NULL DEFAULT 1,
    deleted_at timestamptz,
    deleted_by bigint REFERENCES accounts (id),
    purge_after timestamptz,
    doc_embedding vector,
    doc_embedding_model text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX documents_deleted_at ON documents (deleted_at);
CREATE INDEX documents_category ON documents (category_id);
CREATE INDEX documents_status ON documents (status);

CREATE TABLE document_texts (
    document_id bigint PRIMARY KEY REFERENCES documents (id) ON DELETE CASCADE,
    markdown text NOT NULL,
    converter text,
    quality_note text
);

CREATE TABLE document_versions (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    document_id bigint NOT NULL REFERENCES documents (id) ON DELETE CASCADE,
    version_no integer NOT NULL,
    snapshot jsonb NOT NULL,
    changed_by_kind text NOT NULL CHECK (changed_by_kind IN ('user', 'ai', 'system')),
    changed_by bigint,
    change_set_id bigint REFERENCES change_sets (id),
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (document_id, version_no)
);

CREATE TABLE chunks (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    document_id bigint NOT NULL REFERENCES documents (id) ON DELETE CASCADE,
    ord integer NOT NULL,
    heading_path text,
    text text NOT NULL,
    bigrams text[] NOT NULL DEFAULT '{}',
    UNIQUE (document_id, ord)
);
CREATE INDEX chunks_bigrams_gin ON chunks USING gin (bigrams);

CREATE TABLE chunk_embeddings (
    chunk_id bigint NOT NULL REFERENCES chunks (id) ON DELETE CASCADE,
    model text NOT NULL,
    dim integer NOT NULL,
    embedding vector NOT NULL,
    PRIMARY KEY (chunk_id, model)
);
CREATE INDEX chunk_embeddings_model ON chunk_embeddings (model);

CREATE TABLE star_positions (
    document_id bigint PRIMARY KEY REFERENCES documents (id) ON DELETE CASCADE,
    x double precision NOT NULL,
    y double precision NOT NULL,
    z double precision NOT NULL,
    layout_version integer NOT NULL DEFAULT 1
);

CREATE TABLE jobs (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    kind text NOT NULL,
    lane text NOT NULL CHECK (lane IN ('ingest', 'ai')),
    payload jsonb NOT NULL DEFAULT '{}',
    status text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued', 'running', 'done', 'failed', 'waiting_quota')),
    priority integer NOT NULL DEFAULT 0,
    attempts integer NOT NULL DEFAULT 0,
    run_after timestamptz NOT NULL DEFAULT now(),
    locked_at timestamptz,
    locked_by text,
    last_error text,
    requested_by bigint REFERENCES accounts (id),
    document_id bigint REFERENCES documents (id) ON DELETE SET NULL,
    result jsonb,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX jobs_next ON jobs (lane, status, priority DESC, run_after);

-- 변경 로그: 다른 표를 가리키는 연결 규칙을 두지 않는다. ID와 제목은 글자로 복사한다.
CREATE TABLE audit_log (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    at timestamptz NOT NULL DEFAULT now(),
    actor_kind text NOT NULL CHECK (actor_kind IN ('user', 'ai', 'system')),
    actor_account_id bigint,
    actor_login_id text,
    on_behalf_of text,
    action text NOT NULL,
    target_type text,
    target_id bigint,
    target_title text,
    detail jsonb,
    change_set_id bigint
);
CREATE INDEX audit_log_at ON audit_log (at);
CREATE INDEX audit_log_target ON audit_log (target_id);
CREATE INDEX audit_log_actor ON audit_log (actor_account_id);

CREATE FUNCTION audit_log_block_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION USING MESSAGE = 'audit_log is append-only', ERRCODE = 'restrict_violation';
END;
$$;
CREATE TRIGGER audit_log_no_update_delete BEFORE UPDATE OR DELETE ON audit_log
    FOR EACH ROW EXECUTE FUNCTION audit_log_block_change();
CREATE TRIGGER audit_log_no_truncate BEFORE TRUNCATE ON audit_log
    FOR EACH STATEMENT EXECUTE FUNCTION audit_log_block_change();

CREATE TABLE ai_usage (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    job_id bigint,
    account_id bigint,
    purpose text NOT NULL,
    model text,
    input_tokens integer,
    output_tokens integer,
    counted_tokens integer,
    duration_ms integer,
    estimated boolean NOT NULL DEFAULT false,
    at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ai_usage_at ON ai_usage (at);
"""

DOWN = """
DROP TABLE ai_usage, audit_log, jobs, star_positions, chunk_embeddings, chunks,
    document_versions, document_texts, documents, change_items, change_sets,
    categories, app_settings, accounts CASCADE;
DROP FUNCTION audit_log_block_change();
"""


def upgrade() -> None:
    op.get_bind().exec_driver_sql(UP)


def downgrade() -> None:
    op.get_bind().exec_driver_sql(DOWN)
