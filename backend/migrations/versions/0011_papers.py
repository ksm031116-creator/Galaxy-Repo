"""papers table (FR82): scholarly metadata of a document

Revision ID: 0011
Revises: 0010

Self-contained: needs only `documents` from 0001. Chained after the accounts lane's 0010 (sessions)
so there is a single head.
"""
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

UP = """
CREATE TABLE papers (
    document_id bigint PRIMARY KEY REFERENCES documents (id) ON DELETE CASCADE,
    title text,
    authors text[] NOT NULL DEFAULT '{}',
    year integer,
    venue text,
    doi text,
    arxiv_id text,
    landing_url text,
    pdf_url text,
    open_access boolean NOT NULL DEFAULT false,
    license text,
    source text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX papers_doi ON papers (doi);
CREATE INDEX papers_arxiv_id ON papers (arxiv_id);
"""

DOWN = "DROP TABLE papers;"


def upgrade() -> None:
    op.get_bind().exec_driver_sql(UP)


def downgrade() -> None:
    op.get_bind().exec_driver_sql(DOWN)
