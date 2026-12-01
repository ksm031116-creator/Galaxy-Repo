"""objects table (FR105): git-style object store for version bodies

Revision ID: 0013
Revises: 0012

Creates `objects` and `object_stats`, then moves every inline `body_markdown` of
`document_versions.snapshot` into the object store (idempotent).
"""
from alembic import op

from app.adapters.outbound.postgres.body_migration import inline_bodies_again, move_inline_bodies

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None

UP = """
CREATE TABLE objects (
    hash text PRIMARY KEY,
    kind text NOT NULL DEFAULT 'text' CHECK (kind IN ('text', 'file')),
    raw_size bigint NOT NULL,
    stored_size bigint NOT NULL,
    encoding text NOT NULL CHECK (encoding IN ('zlib', 'delta')),
    base_hash text REFERENCES objects (hash),
    depth integer NOT NULL DEFAULT 0 CHECK (depth BETWEEN 0 AND 10),
    data bytea NOT NULL,
    ref_count integer NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK ((encoding = 'delta') = (base_hash IS NOT NULL))
);
CREATE INDEX objects_base_hash ON objects (base_hash);
CREATE TABLE object_stats (
    name text PRIMARY KEY,
    value bigint NOT NULL DEFAULT 0
);
CREATE INDEX document_versions_body_hash ON document_versions ((snapshot->>'body_hash'));
"""

DOWN = """
DROP INDEX document_versions_body_hash;
DROP TABLE object_stats, objects;
"""


def upgrade() -> None:
    bind = op.get_bind()
    bind.exec_driver_sql(UP)
    move_inline_bodies(bind.connection.driver_connection)


def downgrade() -> None:
    bind = op.get_bind()
    inline_bodies_again(bind.connection.driver_connection)
    bind.exec_driver_sql(DOWN)
