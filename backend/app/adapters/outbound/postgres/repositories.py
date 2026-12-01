"""UnitOfWork 가 속성으로 내놓는 저장소 목록. 기능을 더할 때 한 줄만 더한다.
    REPOSITORY_FACTORIES = {"documents": PgDocumentRepository, ...}
각 값은 psycopg 연결을 받아 저장소를 돌려주는 호출 가능한 것이다.
"""
from app.adapters.outbound.postgres.accounts import PgAccountRepository, PgSessionRepository
from app.adapters.outbound.postgres.ai_jobs import PgAiJobStore
from app.adapters.outbound.postgres.analysis_store import PgAnalysisStore
from app.adapters.outbound.postgres.audit import PgAuditRepository
from app.adapters.outbound.postgres.categories_read import PgCategoriesReadRepository, PgSettingsReadRepository
from app.adapters.outbound.postgres.change_marks import PgChangeMarkRepository
from app.adapters.outbound.postgres.chunks import PgChunkRepository
from app.adapters.outbound.postgres.documents import (
    PgDocumentRepository, PgDocumentTextRepository, PgDocumentVersionRepository,
)
from app.adapters.outbound.postgres.jobs import PgJobRepository
from app.adapters.outbound.postgres.change_sets import PgChangeSetRepository
from app.adapters.outbound.postgres.papers import PgPaperRepository
from app.adapters.outbound.postgres.related import PgRelatedRepository
from app.adapters.outbound.postgres.versions import PgVersionReadRepository
from app.adapters.outbound.postgres.objects import PgObjectRepository
from app.adapters.outbound.postgres.revisions import PgRevisionRepository
from app.adapters.outbound.postgres.yggdrasil import PgDiffStatsRepository, PgYggdrasilRepository
from app.adapters.outbound.postgres.layout import PgLayoutStore
from app.adapters.outbound.postgres.search_index import PgSearchIndex
from app.adapters.outbound.postgres.usage import PgUsageStore
from app.adapters.outbound.postgres.trash import PgAuditReadRepository, PgCategoryTreeRepository, PgTrashRepository

REPOSITORY_FACTORIES: dict = {
    "documents": PgDocumentRepository,
    "document_texts": PgDocumentTextRepository,
    "document_versions": PgDocumentVersionRepository,
    "chunks": PgChunkRepository,
    "jobs": PgJobRepository,
    "audit": PgAuditRepository,
    "categories_read": PgCategoriesReadRepository,
    "settings_read": PgSettingsReadRepository,
    "versions_read": PgVersionReadRepository,
    "change_sets": PgChangeSetRepository,
    "papers": PgPaperRepository,
    "related": PgRelatedRepository,
    "accounts": PgAccountRepository,
    "sessions": PgSessionRepository,
    "trash": PgTrashRepository,
    "category_tree": PgCategoryTreeRepository,
    "audit_read": PgAuditReadRepository,
    "search_index": PgSearchIndex,
    "analysis_store": PgAnalysisStore,
    "ai_jobs": PgAiJobStore,
    "layout": PgLayoutStore,
    "usage": PgUsageStore,
    "objects": PgObjectRepository,
    "revisions": PgRevisionRepository,
    "yggdrasil": PgYggdrasilRepository,
    "diff_stats": PgDiffStatsRepository,
    "change_marks": PgChangeMarkRepository,
}
