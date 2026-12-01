"""change_marks table (FR114): original time and note of imported changes

Revision ID: 0014
Revises: 0013

`version_no` 0 is the first change (created); any other value is the `document_versions`
row that a "new version upload" created. Deleting a document removes its marks.
"""
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None

UP = """
CREATE TABLE change_marks (
    document_id bigint NOT NULL REFERENCES documents (id) ON DELETE CASCADE,
    version_no integer NOT NULL,
    authored_at timestamptz,
    note text,
    PRIMARY KEY (document_id, version_no)
);
"""

DOWN = """
DROP TABLE change_marks;
"""


def upgrade() -> None:
    op.get_bind().exec_driver_sql(UP)


def downgrade() -> None:
    op.get_bind().exec_driver_sql(DOWN)
