"""별 위치 계산 (설계서 §9.1). 같은 입력이면 항상 같은 결과이고, 다른 자료에 의존하지 않는다.

결정 사항:
- 카테고리 중심: 자리 번호 n -> 각도 n x 137.5도, 반지름 60 x sqrt(n). y(위아래)는 0. 0번은 원점.
- 투영표: `random.Random(42)`에서 차원별로 가우스 수 3 x dim개를 뽑아 고정(차원마다 캐시).
  임베딩은 자기 자신의 길이로 나눠(단위 벡터) 투영하고 tanh(v / 1.5)로 (-1, 1)에 누른다.
  "지금 있는 자료 중 최댓값"은 쓰지 않는다.
- 별 위치 = 중심 + 반지름 x (a, 0.25 x b, c). 위아래는 납작하게 줄인다. 기본 반지름 40.
- 임베딩이 없거나 비었거나 NaN/무한대를 품거나 길이가 0이거나 유한하지 않으면 자료 번호의 SHA-256에서 세 수를 만든다.
- "처리 중" 자리: 반지름 1000(또는 화면이 준 반지름) +- 40 의 바깥 고리, 높이 +- 10. 자료 번호로 계산하고 저장하지 않는다.
- 자료 번호는 int/str 어느 쪽이든 str()로 같게 다룬다.
표준 라이브러리만 쓴다.
"""

from __future__ import annotations

import hashlib
import math
import random
from collections.abc import Sequence
from functools import lru_cache

Point = tuple[float, float, float]

GOLDEN_ANGLE_DEG = 137.5
SLOT_SPACING = 60.0
DEFAULT_RADIUS = 40.0
FLATTEN = 0.25
SQUASH_SCALE = 1.5
PROJECTION_SEED = 42
PENDING_RING_RADIUS = 1000.0  # 카테고리 200개(자리 199, 반지름 약 846 + 별 40)까지 고리 안쪽(960) 밖으로 나가지 않는다
PENDING_RING_SPREAD = 40.0
PENDING_HEIGHT = 10.0


def category_center(slot_index: int) -> Point:
    """자리 번호로 정하는 카테고리 중심(나선)."""
    if slot_index < 0:
        raise ValueError("slot_index must be >= 0")
    angle = math.radians(slot_index * GOLDEN_ANGLE_DEG)
    r = SLOT_SPACING * math.sqrt(slot_index)
    return (r * math.cos(angle), 0.0, r * math.sin(angle))


@lru_cache(maxsize=8)
def _matrix(dim: int) -> tuple[tuple[float, ...], ...]:
    rng = random.Random(PROJECTION_SEED)
    return tuple(tuple(rng.gauss(0.0, 1.0) for _ in range(dim)) for _ in range(3))


def project_embedding(embedding: Sequence[float]) -> Point:
    """임베딩을 고정된 투영표로 세 수로 줄이고 tanh로 (-1, 1)에 누른다."""
    if not embedding:
        raise ValueError("embedding is empty")
    if not all(math.isfinite(v) for v in embedding):
        raise ValueError("embedding is not finite")
    norm = math.sqrt(sum(v * v for v in embedding))
    if norm == 0.0 or not math.isfinite(norm):
        raise ValueError("embedding is zero or its norm is not finite")
    rows = _matrix(len(embedding))
    a, b, c = (math.tanh(sum(w * v for w, v in zip(row, embedding)) / norm / SQUASH_SCALE) for row in rows)
    return (a, b, c)


def _hash_floats(salt: str, key: object, n: int = 3) -> list[float]:
    """[0, 1) 범위의 결정적인 수 n개 (n <= 8)."""
    digest = hashlib.sha256(f"{salt}:{key}".encode()).digest()
    return [int.from_bytes(digest[i * 4 : i * 4 + 4], "big") / 2**32 for i in range(n)]


def _unit_offsets(document_key: object, embedding: Sequence[float] | None) -> Point:
    if embedding:
        try:
            return project_embedding(embedding)
        except ValueError:
            pass  # 0·NaN·무한대·너무 작거나 큰 임베딩은 없는 것으로 본다
    u = _hash_floats("star", document_key)
    a, b, c = (math.tanh((2.0 * x - 1.0) * 2.0) for x in u)
    return (a, b, c)


def star_position(
    center: Point,
    document_key: object,
    embedding: Sequence[float] | None,
    radius: float = DEFAULT_RADIUS,
) -> Point:
    """분류된 자료의 별 자리. 처음 한 번만 계산해 저장한다."""
    a, b, c = _unit_offsets(document_key, embedding)
    return (center[0] + radius * a, center[1] + radius * FLATTEN * b, center[2] + radius * c)


def pending_position(document_key: object, ring_radius: float = PENDING_RING_RADIUS) -> Point:
    """분류 전 자료의 임시 "처리 중" 자리(저장하지 않는다). ring_radius 로 전체 묶음 바깥에 둔다(FR118)."""
    u_angle, u_radius, u_height = _hash_floats("pending", document_key)
    angle = 2.0 * math.pi * u_angle
    r = ring_radius + PENDING_RING_SPREAD * (2.0 * u_radius - 1.0)
    return (r * math.cos(angle), PENDING_HEIGHT * (2.0 * u_height - 1.0), r * math.sin(angle))
