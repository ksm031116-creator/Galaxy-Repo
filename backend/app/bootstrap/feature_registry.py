"""기능별 조립 모듈 목록. 기능을 더할 때 한 줄만 더한다.
각 모듈은 `wire(container)` 를 둔다. 서비스는 container.provide("이름", 객체) 로 내놓는다.
예: from app.bootstrap.features import accounts, ingest
"""
from app.bootstrap.features import accounts, ingest, papers, search_ai, yggdrasil

FEATURE_MODULES: list = [ingest, accounts, search_ai, papers, yggdrasil]
