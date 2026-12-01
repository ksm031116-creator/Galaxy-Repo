"""변경마다 더해진·지워진 줄 수를 한 번만 센다 (Yggdrasil 규모).

줄 수는 (옛 본문 지문, 새 본문 지문, 코드 울타리를 벗기는가) → (더해진 줄, 지워진 줄) 로 `diff_stats` 표에 저장한다.
내용이 같은 쌍은 다른 자료에 있어도 한 번만 센다.

- 화면 요청(목록·나무·차이)은 돌려줄 변경의 줄 수만 한 번의 조회로 읽고, 없는 것만 세어 넣는다(`ensure_line_counts`).
- worker 의 예약 고리가 1분마다 `DiffStatsFiller` 로 모자란 줄 수를 찾아 채운다(새 버전 변환·편집·되돌리기 뒤,
  이미 있는 자료 모두). 시간 한도 안에서만 하고, 실패해도 화면 요청이 직접 세므로 느려질 뿐 틀리지 않는다.
"""
from __future__ import annotations

import time
from collections.abc import Callable

from app.application.yggdrasil.history import commits_of
from app.domain.commits import EMPTY_HASH, apply_line_counts, count_lines

FILL_BATCH = 20
FILL_BUDGET_SECONDS = 20.0


def count_keys(uow, keys) -> dict:
    """키마다 본문 글을 꺼내 센다. 본문을 꺼내는 곳은 여기와 차이 보기뿐이다."""
    wanted = sorted({h for k in keys for h in k[:2] if h and h != EMPTY_HASH})
    texts = dict(uow.yggdrasil.texts_for(wanted)) if wanted else {}
    texts[EMPTY_HASH] = ""
    return {k: count_lines(k, texts.get(k[0]) if k[0] else None, texts[k[1]]) for k in keys}


def ensure_line_counts(uow, commits: list[dict]) -> None:
    """이 변경들의 줄 수를 채운다. 저장된 것은 한 번에 읽고, 없는 것만 세어 저장한다."""
    keys = sorted({c["line_key"] for c in commits if c.get("line_key") is not None and c["added_lines"] is None})
    if not keys:
        return
    counts = dict(uow.diff_stats.get_many(keys))
    missing = [k for k in keys if k not in counts]
    if missing:
        fresh = count_keys(uow, missing)
        uow.diff_stats.put_many(fresh)
        counts.update(fresh)
    apply_line_counts(commits, counts)


class DiffStatsFiller:
    """모자란 줄 수 채우기. worker 가 켜질 때와 그 뒤 1분마다 돈다."""

    def __init__(self, uow_factory: Callable, clock: Callable[[], float] = time.monotonic,
                 batch: int = FILL_BATCH) -> None:
        self._uow = uow_factory
        self._clock = clock
        self._batch = batch

    def missing_keys(self) -> list:
        with self._uow() as uow:
            docs, _ = uow.yggdrasil.live_documents()
            keys = sorted({c["line_key"] for history in commits_of(uow, docs).values() for c in history
                           if c["line_key"] is not None})
            have = uow.diff_stats.get_many(keys) if keys else {}
        return [k for k in keys if k not in have]

    def run(self, budget_seconds: float = FILL_BUDGET_SECONDS) -> dict:
        start = self._clock()
        missing = self.missing_keys()
        computed = 0
        for i in range(0, len(missing), self._batch):
            part = missing[i:i + self._batch]
            with self._uow() as uow:
                uow.diff_stats.put_many(count_keys(uow, part))
            computed += len(part)
            if self._clock() - start >= budget_seconds:
                break
        return {"computed": computed, "missing": len(missing) - computed}
