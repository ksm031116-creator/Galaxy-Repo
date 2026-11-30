"""papers table (FR82): scholarly metadata of a document

Revision ID: 0010_papers
Revises: 0001

Self-contained: needs only `documents` from 0001. Other lanes add migrations on top of 0001 as well;
a merge migration joins the heads later.
"""
from alembic import op

revision = "0010_papers"
down_revision = "0001"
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
