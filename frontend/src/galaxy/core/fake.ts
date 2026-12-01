// 서버가 아직 없을 때와 ?demo=N 시험용 가짜 자료. 같은 씨앗이면 항상 같은 결과.
// 별 하나의 자료는 (씨앗, 번호)만으로 정해진다. 그래서 개수를 늘려도 앞의 별은 그대로다.
import { normalizeGalaxy } from "./drill";
import type { Galaxy, GalaxyCategory, GalaxyStar, Vec3 } from "./types";

export const FAKE_NOW = Date.parse("2026-11-30T00:00:00Z");

function mulberry32(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function gaussian(rng: () => number): number {
  const u = Math.max(rng(), 1e-9);
  return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * rng());
}

const TOPICS = ["마케팅", "천문학", "프로그래밍", "경제", "요리", "건강", "역사", "디자인"];
const SUBS = ["기초", "사례"];
const LEAVES = ["노트", "실습"];
const STATUSES = ["queued", "analyzing", "waiting_ai"];

// 서버의 계층 배치(FR118)처럼 아래 묶음이 부모 묶음 안에 들도록 놓는다: 주제 > 기초·사례 > 노트·실습(3단계)
const TOPIC_RING = 150;
const SUB_DISTANCE = 34;
const LEAF_DISTANCE = 12;
const SPREAD = [7, 5, 3.5]; // 단계별 별 퍼짐(표준편차)

interface FakeCategory extends GalaxyCategory {
  topic: number;
  level: number;
}

function buildCategories(): FakeCategory[] {
  const cats: FakeCategory[] = [];
  const golden = 137.5 * (Math.PI / 180);
  TOPICS.forEach((name, k) => {
    const id = k * 100 + 1;
    const a = k * golden;
    const r = TOPIC_RING * Math.sqrt((k + 1) / TOPICS.length);
    const center: Vec3 = [Math.cos(a) * r, (k % 3) * 2 - 2, Math.sin(a) * r];
    cats.push({ id, parent_id: null, name, color_index: k, center, document_count: 0, total_document_count: 0, radius: 0, topic: k, level: 0 });
    SUBS.forEach((sub, j) => {
      const sa = a + (j === 0 ? 1.2 : -1.2);
      const subId = id + (j + 1) * 10;
      const subCenter: Vec3 = [center[0] + Math.cos(sa) * SUB_DISTANCE, center[1], center[2] + Math.sin(sa) * SUB_DISTANCE];
      cats.push({ id: subId, parent_id: id, name: `${name} ${sub}`, color_index: k, center: subCenter, document_count: 0, total_document_count: 0, radius: 0, topic: k, level: 1 });
      LEAVES.forEach((leaf, l) => {
        const la = sa + (l === 0 ? 1.4 : -1.4);
        cats.push({
          id: subId + l + 1,
          parent_id: subId,
          name: `${name} ${sub} ${leaf}`,
          color_index: k,
          center: [subCenter[0] + Math.cos(la) * LEAF_DISTANCE, subCenter[1], subCenter[2] + Math.sin(la) * LEAF_DISTANCE],
          document_count: 0,
          total_document_count: 0,
          radius: 0,
          topic: k,
          level: 2,
        });
      });
    });
  });
  return cats;
}

export interface FakeOptions {
  seed?: number;
  now?: number;
}

export function generateFakeGalaxy(count: number, options: FakeOptions = {}): Galaxy {
  const seed = options.seed ?? 1;
  const now = options.now ?? FAKE_NOW;
  const all = buildCategories();
  const byLevel = [0, 1, 2].map((lv) => all.filter((c) => c.level === lv));
  const byId = new Map(all.map((c) => [c.id, c]));
  const stars: GalaxyStar[] = [];

  for (let i = 0; i < count; i++) {
    const rng = mulberry32(seed * 1_000_003 + i * 7919 + 1);
    const pending = i % 33 === 32;
    const u = rng();
    const level = u < 0.12 ? 0 : u < 0.27 ? 1 : 2; // 주제에 바로 12%, 중간 15%, 맨 아래 73%
    const pool = byLevel[level];
    const cat = pool[Math.floor(rng() * pool.length)];
    let position: Vec3;
    if (pending) {
      const a = rng() * Math.PI * 2;
      // 서버 약속과 같게, 분류된 별 전체 묶음에서 아주 먼 고리(반지름 약 1000)에 놓는다
      const r = 975 + rng() * 50;
      position = [Math.cos(a) * r, (rng() - 0.5) * 6, Math.sin(a) * r];
    } else {
      const sd = SPREAD[cat.level];
      position = [cat.center[0] + gaussian(rng) * sd, cat.center[1] + gaussian(rng) * sd * 0.3, cat.center[2] + gaussian(rng) * sd];
    }
    const ageDays = Math.pow(rng(), 3) * 700;
    stars.push({
      document_id: i + 1,
      title: `${TOPICS[cat.topic]} 노트 ${i + 1}`,
      category_id: cat.id,
      position,
      pending,
      status: pending ? STATUSES[Math.floor(rng() * STATUSES.length)] : "done",
      created_at: new Date(now - ageDays * 86_400_000).toISOString(),
    });
  }

  for (const s of stars) if (!s.pending) byId.get(s.category_id)!.document_count++;
  // 묶음 반지름·아래까지 합친 수는 서버처럼 계산해 채운다(별과 아래 중심을 감싼다)
  const categories: GalaxyCategory[] = all.map(({ topic: _topic, level: _level, ...c }) => ({ ...c, radius: Number.NaN, total_document_count: Number.NaN }));
  return normalizeGalaxy({ layout_version: 1, categories, stars });
}

/** 가짜 검색: 제목에 검색어가 들어 있는 별의 document_id */
export function fakeSearch(galaxy: Galaxy, query: string): number[] {
  const q = query.trim().toLowerCase();
  if (!q) return [];
  return galaxy.stars.filter((s) => s.title.toLowerCase().includes(q)).map((s) => s.document_id);
}
