"""diff_stats table and document_texts.body_hash (Yggdrasil at scale)

Revision ID: 0016
Revises: 0014 (0015_category_root 가 합쳐지면 그 뒤에 잇는다 — 아래 down_revision 한 줄)

- `diff_stats`: (old body hash, new body hash, unfence code?) -> (added lines, removed lines).
  The first change of a document uses old_hash = ''. Same pair = counted once.
- `document_texts.body_hash`: sha256 of the current body (UTF-8, hex), kept by a trigger so every
  writer (convert, edit, restore, backup restore) keeps it right. It is the same value as the
  object store hash and the value commit ids were always built from, so ids do not change.
"""
from alembic import op

revision = "0016"
down_revision = "0014"
branch_labels = None
depends_on = None

UP = """
CREATE TABLE diff_stats (
    old_hash text NOT NULL,
    new_hash text NOT NULL,
    code boolean NOT NULL,
    added integer NOT NULL CHECK (added >= 0),
    removed integer NOT NULL CHECK (removed >= 0),
    PRIMARY KEY (old_hash, new_hash, code)
);

ALTER TABLE document_texts ADD COLUMN body_hash text;

CREATE FUNCTION document_texts_body_hash() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    NEW.body_hash := encode(sha256(convert_to(NEW.markdown, 'UTF8')), 'hex');
    RETURN NEW;
END $$;

CREATE TRIGGER document_texts_body_hash BEFORE INSERT OR UPDATE OF markdown ON document_texts
    FOR EACH ROW EXECUTE FUNCTION document_texts_body_hash();

UPDATE document_texts SET body_hash = encode(sha256(convert_to(markdown, 'UTF8')), 'hex');
CREATE INDEX document_texts_body_hash ON document_texts (body_hash);
"""

DOWN = """
DROP INDEX document_texts_body_hash;
DROP TRIGGER document_texts_body_hash ON document_texts;
DROP FUNCTION document_texts_body_hash();
ALTER TABLE document_texts DROP COLUMN body_hash;
DROP TABLE diff_stats;
"""


def upgrade() -> None:
    op.get_bind().exec_driver_sql(UP)


def downgrade() -> None:
    op.get_bind().exec_driver_sql(DOWN)
