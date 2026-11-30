// 서버가 아직 없을 때와 ?demo=N 시험용 가짜 자료. 같은 씨앗이면 항상 같은 결과.
// 별 하나의 자료는 (씨앗, 번호)만으로 정해진다. 그래서 개수를 늘려도 앞의 별은 그대로다.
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
const STATUSES = ["queued", "analyzing", "waiting_ai"];

function buildCategories(): GalaxyCategory[] {
  const cats: GalaxyCategory[] = [];
  const golden = 137.5 * (Math.PI / 180);
  TOPICS.forEach((name, k) => {
    const id = k * 10 + 1;
    const r = 55 + 22 * Math.sqrt(k);
    const a = k * golden;
    const center: Vec3 = [Math.cos(a) * r, (k % 3) * 2 - 2, Math.sin(a) * r];
    cats.push({ id, parent_id: null, name, color_index: k, center, document_count: 0 });
    SUBS.forEach((sub, j) => {
      const sa = a + (j === 0 ? 0.9 : -0.9);
      cats.push({
        id: id + j + 1,
        parent_id: id,
        name: `${name} ${sub}`,
        color_index: k,
        center: [center[0] + Math.cos(sa) * 14, center[1], center[2] + Math.sin(sa) * 14],
        document_count: 0,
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
  const categories = buildCategories();
  const leafIds = categories.filter((c) => c.parent_id !== null).map((c) => c.id);
  const byId = new Map(categories.map((c) => [c.id, c]));
  const stars: GalaxyStar[] = [];

  for (let i = 0; i < count; i++) {
    const rng = mulberry32(seed * 1_000_003 + i * 7919 + 1);
    const pending = i % 33 === 32;
    const catId = rng() < 0.15 ? categories[Math.floor(rng() * TOPICS.length) * 3].id : leafIds[Math.floor(rng() * leafIds.length)];
    const cat = byId.get(catId)!;
    let position: Vec3;
    if (pending) {
      const a = rng() * Math.PI * 2;
      // 서버 약속과 같게, 분류된 별들에서 아주 먼 고리(반지름 약 1000)에 놓는다
      const r = 975 + rng() * 50;
      position = [Math.cos(a) * r, (rng() - 0.5) * 6, Math.sin(a) * r];
    } else {
      const s = cat.parent_id === null ? 9 : 6;
      position = [cat.center[0] + gaussian(rng) * s, cat.center[1] + gaussian(rng) * s * 0.3, cat.center[2] + gaussian(rng) * s];
    }
    const ageDays = Math.pow(rng(), 3) * 700;
    const topic = TOPICS[Math.floor(cat.id / 10)];
    stars.push({
      document_id: i + 1,
      title: `${topic} 노트 ${i + 1}`,
      category_id: catId,
      position,
      pending,
      status: pending ? STATUSES[Math.floor(rng() * STATUSES.length)] : "done",
      created_at: new Date(now - ageDays * 86_400_000).toISOString(),
    });
  }

  for (const s of stars) if (!s.pending) byId.get(s.category_id)!.document_count++;
  return { layout_version: 1, categories, stars };
}

/** 가짜 검색: 제목에 검색어가 들어 있는 별의 document_id */
export function fakeSearch(galaxy: Galaxy, query: string): number[] {
  const q = query.trim().toLowerCase();
  if (!q) return [];
  return galaxy.stars.filter((s) => s.title.toLowerCase().includes(q)).map((s) => s.document_id);
}
