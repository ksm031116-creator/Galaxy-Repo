"""화면에 코드로 돌려줄 오류. HTTP 상태는 어댑터가 코드로 정한다."""


class AppError(Exception):
    def __init__(self, code: str, detail: dict | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail or {}
