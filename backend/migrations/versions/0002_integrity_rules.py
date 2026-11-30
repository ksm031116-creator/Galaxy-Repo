"""integrity rules from the code review: unique slots, one protected uncategorized, file hash, login case

Revision ID: 0002
Revises: 0001
"""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

UP = """
-- 카테고리 자리 번호는 겹칠 수 없다(비어 있는 것은 여럿 가능). 겹치면 만드는 쪽이 다음 번호로 다시 한다.
CREATE UNIQUE INDEX categories_slot_index_unique ON categories (slot_index) WHERE slot_index IS NOT NULL;

-- 시스템 카테고리("미분류")는 하나뿐이다.
CREATE UNIQUE INDEX categories_single_system ON categories ((true)) WHERE created_by_kind = 'system';

-- 미분류는 지우거나, 휴지통에 넣거나, 다른 카테고리에 합치거나, 시스템 표시를 뗄 수 없다.
CREATE FUNCTION categories_protect_uncategorized() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        IF OLD.created_by_kind = 'system' THEN
            RAISE EXCEPTION USING MESSAGE = 'the uncategorized category cannot be deleted', ERRCODE = 'restrict_violation';
        END IF;
        RETURN OLD;
    END IF;
    IF OLD.created_by_kind = 'system' AND (
        NEW.created_by_kind <> 'system' OR NEW.deleted_at IS NOT NULL OR NEW.merged_into_id IS NOT NULL) THEN
        RAISE EXCEPTION USING MESSAGE = 'the uncategorized category cannot be removed or merged', ERRCODE = 'restrict_violation';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER categories_protect_uncategorized BEFORE UPDATE OR DELETE ON categories
    FOR EACH ROW EXECUTE FUNCTION categories_protect_uncategorized();

-- 파일 자료는 원본 지문이 꼭 있다(원본 내려받기와 겹침 판단에 쓴다).
ALTER TABLE documents ADD CONSTRAINT documents_file_has_hash CHECK (kind <> 'file' OR content_hash IS NOT NULL);

-- 로그인 ID는 대소문자를 가리지 않고 겹칠 수 없다.
CREATE UNIQUE INDEX accounts_login_id_ci ON accounts (lower(login_id));
"""

DOWN = """
DROP INDEX accounts_login_id_ci;
ALTER TABLE documents DROP CONSTRAINT documents_file_has_hash;
DROP TRIGGER categories_protect_uncategorized ON categories;
DROP FUNCTION categories_protect_uncategorized();
DROP INDEX categories_single_system;
DROP INDEX categories_slot_index_unique;
"""


def upgrade() -> None:
    op.get_bind().exec_driver_sql(UP)


def downgrade() -> None:
    op.get_bind().exec_driver_sql(DOWN)
