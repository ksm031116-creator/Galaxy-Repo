"""HTTP 라우터를 내놓는 모듈 목록. 기능을 더할 때 이 목록에 한 줄만 더한다.
각 모듈은 `build_router(container) -> APIRouter` 를 둔다.
예: from . import documents  →  ROUTER_MODULES = [health, documents]
"""
from . import audit, auth, categories, documents, galaxy_relayout, health, papers, quotas, reads, search, trash, versions, yggdrasil

ROUTER_MODULES: list = [health, documents, reads, auth, audit, trash, search, galaxy_relayout, versions, papers,
                        quotas, yggdrasil, categories]
