"""글자 지문으로 숫자를 만드는 가짜 Embedder. 같은 글이면 항상 같은 결과다(테스트용)."""
import hashlib
import math

DIM = 8


class FakeEmbedder:
    model_name = "fake-hash-8"

    def _vec(self, text: str) -> list[float]:
        digest = hashlib.sha256(text.encode()).digest()
        raw = [b - 127.5 for b in digest[:DIM]]
        norm = math.sqrt(sum(v * v for v in raw)) or 1.0
        return [v / norm for v in raw]

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vec(text)
