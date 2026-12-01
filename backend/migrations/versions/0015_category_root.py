"""documents.category_root_id (FR116): the category an owner pinned a document under

Revision ID: 0015
Revises: 0014

`category_root_id` is the top of the subtree the AI may file the document in. It is
cleared (SET NULL) if the category row is ever removed; a soft-deleted or merged
category is treated as "no root" by the application.
"""
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

UP = """
ALTER TABLE documents ADD COLUMN category_root_id bigint NULL REFERENCES categories (id) ON DELETE SET NULL;
CREATE INDEX documents_category_root_id ON documents (category_root_id) WHERE category_root_id IS NOT NULL;
"""

DOWN = """
DROP INDEX documents_category_root_id;
ALTER TABLE documents DROP COLUMN category_root_id;
"""


def upgrade() -> None:
    op.get_bind().exec_driver_sql(UP)


def downgrade() -> None:
    op.get_bind().exec_driver_sql(DOWN)
