"""작업 처리기 등록부. 기능마다 모듈 하나가 register(registry, container) 를 둔다."""
from collections.abc import Callable, Iterable

from app.application.ports.jobs import LANES, Job

Handler = Callable[[Job], None]


class JobHandlerRegistry:
    def __init__(self) -> None:
        self._handlers: dict[tuple[str, str], Handler] = {}
        self.scheduled: list[tuple[str, Callable[[], None]]] = []

    def handler(self, kind: str, lane: str, fn: Handler) -> None:
        if lane not in LANES:
            raise ValueError(f"unknown lane: {lane}")
        if (lane, kind) in self._handlers:
            raise ValueError(f"duplicate handler: {lane}/{kind}")
        self._handlers[(lane, kind)] = fn

    def schedule(self, name: str, fn: Callable[[], None]) -> None:
        """1분마다 도는 예약 고리에 일을 더한다."""
        self.scheduled.append((name, fn))

    def handler_for(self, lane: str, kind: str) -> Handler | None:
        return self._handlers.get((lane, kind))

    def is_empty(self) -> bool:
        return not self._handlers and not self.scheduled


def load_handlers(registry: JobHandlerRegistry, modules: Iterable, container) -> None:
    for module in modules:
        module.register(registry, container)
