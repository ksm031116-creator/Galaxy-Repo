"""AI 답 검사와 정리 (설계 §6.2, §6.5 AI08). 검사를 통과한 칸만 저장한다.

결정 사항(설계가 비워 둔 부분):
- 모양이 틀리면(객체가 아님, 제목·요약이 비었음, 보내지 않은 카테고리 번호) `InvalidAiOutput`.
- 길이만 넘친 칸은 잘라서 쓴다(제목 120자, 요약 3줄·600자, 이유 1줄·200자, 핵심 단어 8개).
  모델이 한 줄 더 쓴 것 때문에 토큰을 다시 쓰지 않기 위해서다. 잘라도 정해진 형식은 지킨다.
- 카테고리 이름: NFKC, 제어 문자·줄바꿈은 공백, 표시 문자 ``<>{}[]#*`|\\/"'`` 는 지운다. 1~30자.
- 1단계는 한 단계 카테고리라서 `new_category_path`가 길면 맨 앞 이름만 쓴다.
- 새 이름이 이미 있는 이름과 같으면(띄어쓰기·대소문자 무시) 그 카테고리를 쓴다. "미분류"는 새로 만들지 않는다.
- 카테고리를 못 정하면 "미분류"다.
- 점검 제안: 5개까지, 카테고리 하나는 한 번만 다룬다. 없는 번호·"미분류"·split은 버린다.
표준 라이브러리만 쓴다.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass

MAX_TITLE_LEN = 120
MAX_SUMMARY_LEN = 600
MAX_SUMMARY_LINES = 3
MAX_KEYWORDS = 8
MAX_KEYWORD_LEN = 30
MAX_CATEGORY_NAME_LEN = 30
MAX_CATEGORY_DESCRIPTION_LEN = 200
MAX_REASON_LEN = 200
MAX_REVIEW_ACTIONS = 5
MAX_SPLIT_GROUPS = 6
SPLIT_MIN_DOCUMENTS = 20  # 이 수보다 많이 든 카테고리만 나눈다(FR17)
MAX_ANSWER_LEN = 1500

_STRIP_CHARS = set("<>{}[]#*`|\\/\"'")


class InvalidAiOutput(ValueError):
    """AI 답이 정해진 틀에 맞지 않는다."""


@dataclass(frozen=True)
class Analysis:
    title: str
    summary: str
    keywords: tuple[str, ...]
    category_id: int | None  # None이면 new_path를 따라 만든다
    new_category: tuple[str, str] | None  # (맨 아래 이름, 설명)
    reason: str
    new_path: tuple[str, ...] = ()  # 맨 위부터 이름 목록(최대 깊이로 자른 것). 있는 노드는 부르는 쪽이 다시 쓴다


@dataclass(frozen=True)
class SplitGroup:
    name: str
    description: str
    document_ids: tuple[int, ...]


@dataclass(frozen=True)
class ReviewAction:
    type: str  # merge | rename | split
    category_ids: tuple[int, ...]
    into_id: int | None
    new_name: str | None
    reason: str
    groups: tuple[SplitGroup, ...] = ()  # split일 때: 만들 하위 카테고리와 옮길 자료


@dataclass(frozen=True)
class AnswerCitation:
    chunk_id: int
    quote: str


@dataclass(frozen=True)
class Answer:
    found: bool
    answer: str
    citations: tuple[AnswerCitation, ...]


def _one_line(text: str) -> str:
    folded = unicodedata.normalize("NFKC", text)
    cleaned = "".join(" " if unicodedata.category(ch)[0] in ("C", "Z") else ch for ch in folded)
    return " ".join(cleaned.split())


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _name_key(name: str) -> str:
    return "".join(name.split()).casefold()


def sanitize_category_name(value: object) -> str | None:
    """카테고리 이름을 정리한다. 쓸 수 없으면 None."""
    if not isinstance(value, str):
        return None
    name = "".join(ch for ch in _one_line(value) if ch not in _STRIP_CHARS)
    name = " ".join(name.split())
    if not name or len(name) > MAX_CATEGORY_NAME_LEN:
        return None
    return name


def _text_field(raw: Mapping, key: str) -> str:
    value = raw.get(key)
    return value if isinstance(value, str) else ""


def _summary(value: str) -> str:
    lines = [" ".join(_one_line(line).split()) for line in value.replace("\r", "\n").split("\n")]
    lines = [line for line in lines if line][:MAX_SUMMARY_LINES]
    return "\n".join(lines)[:MAX_SUMMARY_LEN].strip()


def _keywords(value: object) -> tuple[str, ...]:
    if not isinstance(value, list):
        return ()
    out: list[str] = []
    for item in value:
        if not isinstance(item, str):
            continue
        word = _one_line(item)
        if word and len(word) <= MAX_KEYWORD_LEN and word not in out:
            out.append(word)
        if len(out) == MAX_KEYWORDS:
            break
    return tuple(out)


def clean_path(raw: object, max_depth: int) -> tuple[str, ...]:
    """AI가 준 이름 목록을 다듬는다. 못 쓸 이름에서 끊고, 최대 깊이로 자른다."""
    if not isinstance(raw, list):
        return ()
    out: list[str] = []
    for item in raw[: max(max_depth, 0)]:
        name = sanitize_category_name(item)
        if name is None:
            break
        out.append(name)
    return tuple(out)


REASON_COPY_RUN = 20


def reason_copies_document(reason: str, document_text: str | None, run: int = REASON_COPY_RUN) -> bool:
    """분류 이유에 문서 본문의 글이 `run`자 이상 그대로 들어 있는가. 문서 안의 지시문을 옮겨 적은 것을 걸러낸다(AI08)."""
    if not reason or not document_text or len(reason) < run:
        return False
    text = " ".join(unicodedata.normalize("NFKC", document_text).split()).casefold()
    r = " ".join(unicodedata.normalize("NFKC", reason).split()).casefold()
    return any(r[i:i + run] in text for i in range(len(r) - run + 1))


def validate_analysis(raw: object, categories: Mapping[int, str], uncategorized_id: int,
                      max_depth: int = 1) -> Analysis:
    """요약·분류 답을 검사한다. categories: 보낸 카테고리 번호 -> 이름. max_depth: 새 경로의 최대 깊이."""
    if not isinstance(raw, Mapping):
        raise InvalidAiOutput("analysis: not an object")
    title = _one_line(_text_field(raw, "title"))[:MAX_TITLE_LEN].strip()
    if not title:
        raise InvalidAiOutput("analysis: empty title")
    summary = _summary(_text_field(raw, "summary"))
    if not summary:
        raise InvalidAiOutput("analysis: empty summary")
    reason = _one_line(_text_field(raw, "reason").split("\n")[0])[:MAX_REASON_LEN].strip()

    category_id: int | None = None
    new_category: tuple[str, str] | None = None
    new_path: tuple[str, ...] = ()
    raw_id = raw.get("category_id")
    if raw_id is not None:
        if not _is_int(raw_id) or raw_id not in categories:
            raise InvalidAiOutput("analysis: category_id was not offered")
        category_id = raw_id
    else:
        new_path = clean_path(raw.get("new_category_path"), max_depth)
        if not new_path:
            category_id = uncategorized_id
        else:
            description = _one_line(_text_field(raw, "new_category_description"))[:MAX_CATEGORY_DESCRIPTION_LEN]
            new_category = (new_path[-1], description)
    return Analysis(title, summary, _keywords(raw.get("keywords")), category_id, new_category, reason, new_path)


def _split_groups(item: Mapping, offered: frozenset[int]) -> tuple[SplitGroup, ...]:
    raw_groups = item.get("groups")
    out: list[SplitGroup] = []
    seen_names: set[str] = set()
    taken: set[int] = set()
    for g in raw_groups if isinstance(raw_groups, list) else []:
        if len(out) == MAX_SPLIT_GROUPS:
            break
        if not isinstance(g, Mapping):
            continue
        name = sanitize_category_name(g.get("name"))
        ids_raw = g.get("document_ids")
        ids = [i for i in dict.fromkeys(ids_raw) if _is_int(i) and i in offered and i not in taken]             if isinstance(ids_raw, list) else []
        if name is None or not ids or _name_key(name) in seen_names:
            continue
        seen_names.add(_name_key(name))
        taken.update(ids)
        out.append(SplitGroup(name, _one_line(_text_field(g, "description"))[:MAX_CATEGORY_DESCRIPTION_LEN], tuple(ids)))
    return tuple(out)


def validate_review(raw: object, categories: Mapping[int, str], uncategorized_id: int,
                    splittable: Mapping[int, frozenset[int]] | None = None) -> list[ReviewAction]:
    """카테고리 점검 답을 검사한다. 쓸 수 없는 제안은 버린다.

    splittable: 나눌 수 있는 카테고리 번호 -> 그 안에서 옮겨도 되는(잠기지 않은, 보낸) 자료 번호. 없으면 split은 모두 버린다.
    """
    if not isinstance(raw, Mapping):
        raise InvalidAiOutput("review: not an object")
    actions = raw.get("actions")
    if not isinstance(actions, list):
        return []
    known = {cid for cid in categories if cid != uncategorized_id}
    used: set[int] = set()
    out: list[ReviewAction] = []
    for item in actions:
        if len(out) == MAX_REVIEW_ACTIONS:
            break
        if not isinstance(item, Mapping):
            continue
        ids_raw = item.get("category_ids")
        ids = [i for i in ids_raw if _is_int(i)] if isinstance(ids_raw, list) else []
        ids = list(dict.fromkeys(ids))
        reason = _one_line(_text_field(item, "reason"))[:MAX_REASON_LEN]
        kind = item.get("type")
        if kind == "merge":
            into = item.get("into_id")
            if not _is_int(into) or into not in known:
                continue
            sources = [i for i in ids if i != into]
            if not sources or any(i not in known for i in sources):
                continue
            touched = {into, *sources}
            if touched & used:
                continue
            used |= touched
            out.append(ReviewAction("merge", tuple(sources), into, None, reason))
        elif kind == "split":
            if len(ids) != 1 or ids[0] not in known or ids[0] in used or ids[0] not in (splittable or {}):
                continue
            groups = _split_groups(item, splittable[ids[0]])
            if not groups:
                continue
            used.add(ids[0])
            out.append(ReviewAction("split", (ids[0],), None, None, reason, groups))
        elif kind == "rename":
            if len(ids) != 1 or ids[0] not in known or ids[0] in used:
                continue
            name = sanitize_category_name(item.get("new_name"))
            if name is None or _name_key(name) == _name_key(categories[uncategorized_id]):
                continue
            used.add(ids[0])
            out.append(ReviewAction("rename", (ids[0],), None, name, reason))
    return out


def validate_answer(raw: object) -> Answer:
    """근거 붙인 답변을 검사한다. 인용의 실제 확인은 citations.filter_valid_citations가 한다."""
    if not isinstance(raw, Mapping):
        raise InvalidAiOutput("answer: not an object")
    found = raw.get("found")
    if not isinstance(found, bool):
        raise InvalidAiOutput("answer: found is not a boolean")
    if not found:
        return Answer(False, "", ())
    text = _text_field(raw, "answer").strip()
    if not text:
        raise InvalidAiOutput("answer: empty answer")
    if len(text) > MAX_ANSWER_LEN:
        raise InvalidAiOutput("answer: too long")
    citations: list[AnswerCitation] = []
    items = raw.get("citations")
    for item in items if isinstance(items, list) else []:
        if isinstance(item, Mapping) and _is_int(item.get("chunk_id")) and isinstance(item.get("quote"), str):
            citations.append(AnswerCitation(item["chunk_id"], item["quote"]))
    return Answer(True, text, tuple(citations))
