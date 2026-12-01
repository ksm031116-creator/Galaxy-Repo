"""FR105 객체 저장소 (메모리 가짜 저장소 위에서)."""
import random

import pytest

from app.application.objects.store import ObjectStoreService
from app.application.ports.objects import ObjectRow


class FakeObjects:
    def __init__(self):
        self.rows: dict[str, ObjectRow] = {}
        self.dedup = 0

    def get(self, hash):
        return self.rows.get(hash)

    def insert(self, row):
        self.rows[row.hash] = row

    def add_ref(self, hash):
        r = self.rows[hash]
        self.rows[hash] = ObjectRow(**{**r.__dict__, "ref_count": r.ref_count + 1})

    def count_dedup(self):
        self.dedup += 1

    def stats(self):
        rows = list(self.rows.values())
        return {"objects": len(rows), "full_objects": sum(r.encoding == "zlib" for r in rows),
                "delta_objects": sum(r.encoding == "delta" for r in rows),
                "raw_bytes": sum(r.raw_size * r.ref_count for r in rows),
                "stored_bytes": sum(r.stored_size for r in rows), "deduplicated": self.dedup}


def korean_document(lines=300):
    rng = random.Random(7)
    words = ["브랜드", "리뉴얼", "사례", "고객", "경험", "전략", "분석", "캠페인", "성과", "시장", "데이터", "디자인"]
    return [f"{i + 1}. " + " ".join(rng.choice(words) for _ in range(rng.randint(8, 16))) + "입니다." for i in range(lines)]


def test_same_body_ten_times_is_one_object():
    repo = FakeObjects()
    store = ObjectStoreService(repo)
    hashes = {store.put_text("같은 본문\n입니다.") for _ in range(10)}
    assert len(hashes) == 1
    s = store.stats()
    assert s["objects"] == 1 and s["deduplicated"] == 9 and repo.rows[hashes.pop()].ref_count == 10


def test_twenty_one_line_edits_use_at_most_30_percent_of_full_copies():
    repo = FakeObjects()
    store = ObjectStoreService(repo)
    lines = korean_document()
    base, texts, hashes = None, [], []
    for v in range(20):
        lines = list(lines)
        lines[(v * 13) % 300] = f"{v}번째 고친 줄입니다. 새로운 내용 {v * 31}"
        text = "\n".join(lines)
        h = store.put_text(text, base)
        texts.append(text)
        hashes.append(h)
        base = h
    full_copies = sum(len(t.encode()) for t in texts)
    s = store.stats()
    assert s["stored_bytes"] <= 0.30 * full_copies
    assert s["raw_bytes"] == full_copies
    assert all(store.get_text(h) == t for h, t in zip(hashes, texts))
    print("FR105 measured:", s["stored_bytes"], full_copies, s["saved_ratio"], s["full_objects"], s["delta_objects"])


def test_depth_never_exceeds_ten_and_a_full_object_follows():
    repo = FakeObjects()
    store = ObjectStoreService(repo)
    lines, base, hashes = korean_document(), None, []
    for v in range(35):
        lines = list(lines)
        lines[v] = f"고침 {v}"
        h = store.put_text("\n".join(lines), base)
        hashes.append(h)
        base = h
    depths = [repo.rows[h].depth for h in hashes]
    assert max(depths) == 10
    assert depths[:12] == [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 0]
    assert sum(r.encoding == "zlib" for r in repo.rows.values()) == 4


def test_unrelated_base_falls_back_to_full_when_delta_is_not_smaller():
    repo = FakeObjects()
    store = ObjectStoreService(repo)
    a = store.put_text("가나다\n" * 50)
    b = store.put_text("전혀 다른 글 ABCDEFG", a)
    assert repo.rows[b].encoding == "zlib" and store.get_text(b) == "전혀 다른 글 ABCDEFG"


def test_random_versions_read_back_exactly_with_special_texts():
    repo = FakeObjects()
    store = ObjectStoreService(repo)
    rng = random.Random(99)
    pool = ["", "\n", "끝 개행 없음", "a\r\nb\r\n", "😀\n𠮷", "긴" * 20_000]
    lines = korean_document(80)
    base, seen = None, {}
    for _ in range(120):
        if rng.random() < 0.15:
            text = rng.choice(pool)
        else:
            lines = list(lines)
            lines[rng.randrange(len(lines))] = "x" + str(rng.random())
            text = "\n".join(lines) + rng.choice(["", "\n"])
        h = store.put_text(text, base)
        seen[h] = text
        base = h
    assert all(store.get_text(h) == t for h, t in seen.items())


def test_missing_object_raises():
    with pytest.raises(KeyError):
        ObjectStoreService(FakeObjects()).get_text("0" * 64)


def test_saved_ratio_is_zero_when_empty():
    assert ObjectStoreService(FakeObjects()).stats()["saved_ratio"] == 0.0
