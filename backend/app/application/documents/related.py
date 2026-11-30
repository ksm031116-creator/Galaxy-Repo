"""관련 자료 (FR33): 문서 단위 숫자의 코사인 유사도가 기준 이상인 자료."""
from collections.abc import Callable

from app.application.documents.views import summary_view
from app.application.errors import AppError
from app.domain.related import MIN_SCORE, clamp_limit, select_related


class RelatedService:
    def __init__(self, uow_factory: Callable, model_name: Callable[[], str]) -> None:
        self._uow = uow_factory
        self._model = model_name

    def related(self, doc_id: int, limit: int | None = None) -> dict:
        n = clamp_limit(limit)
        with self._uow() as uow:
            if uow.documents.get(doc_id) is None:
                raise AppError("document.not_found")
            scores = uow.related.scores(doc_id, self._model(), MIN_SCORE)  # 숫자가 없으면 None
            picked = select_related(scores, n) if scores else []
            items = []
            for other_id, score in picked:
                other = uow.documents.get(other_id)
                if other is not None:
                    items.append({"document": summary_view(other), "score": score})
        return {"items": items}
