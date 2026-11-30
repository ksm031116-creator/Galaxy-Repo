"""UnitOfWork 가 속성으로 내놓는 저장소 목록. 기능을 더할 때 한 줄만 더한다.
    REPOSITORY_FACTORIES = {"documents": PgDocumentRepository, ...}
각 값은 psycopg 연결을 받아 저장소를 돌려주는 호출 가능한 것이다.
"""

REPOSITORY_FACTORIES: dict = {}
