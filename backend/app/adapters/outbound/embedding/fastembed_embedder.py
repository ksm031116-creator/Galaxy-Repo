"""fastembed 기반 Embedder (설계 §8.3). 모델은 처음 쓸 때 읽고(느긋한 로딩), 파일은 models 볼륨에 둔다."""
import threading

DEFAULT_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"  # 숫자 384개


class FastEmbedEmbedder:
    def __init__(self, cache_dir: str, model_name: str = DEFAULT_MODEL, batch_size: int = 32) -> None:
        self.model_name = model_name
        self._cache_dir = cache_dir
        self._batch = batch_size
        self._model = None
        self._lock = threading.Lock()

    def _load(self):
        with self._lock:
            if self._model is None:
                from fastembed import TextEmbedding

                self._model = TextEmbedding(model_name=self.model_name, cache_dir=self._cache_dir)
        return self._model

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        return [[float(v) for v in vec] for vec in self._load().embed(texts, batch_size=self._batch)]

    def embed_query(self, text: str) -> list[float]:
        return [float(v) for v in next(iter(self._load().embed([text])))]
