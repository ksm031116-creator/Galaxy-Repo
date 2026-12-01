// 은하 화면이 서버와 주고받는 창구. 화면 쪽은 GalaxyApi 만 안다(진짜 / 데모 둘 다 같은 모양).
import { apiFetch } from "../shared/api/client";
import { normalizeGalaxy } from "./core/drill";
import { fakeSearch, generateFakeGalaxy } from "./core/fake";
import type { Galaxy } from "./core/types";

export interface DocumentInfo {
  id: number;
  title: string;
  summary: string | null;
  status: string;
  status_detail: string | null;
}

export interface GalaxyApi {
  getGalaxy(): Promise<Galaxy>;
  /** 검색에 걸린 document_id 목록 */
  search(query: string): Promise<number[]>;
  getDocument(id: number): Promise<DocumentInfo>;
  /** 다시 배치를 시키고 끝날 때까지 기다린다 */
  relayout(): Promise<void>;
}

interface SearchResponse {
  results: Array<{ document: { id: number } }>;
}
interface JobResponse {
  status: string;
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

export const realApi: GalaxyApi = {
  // radius·total_document_count 가 없던 서버(또는 기록)면 화면에서 계산해 채운다(FR118)
  getGalaxy: async () => normalizeGalaxy(await apiFetch<Galaxy>("/api/galaxy")),

  // 서버는 limit 을 50 으로 자른다(계약 "검색과 AI 답변")
  async search(query) {
    const res = await apiFetch<SearchResponse>(`/api/search?q=${encodeURIComponent(query)}&limit=50`);
    return [...new Set(res.results.map((r) => r.document.id))];
  },

  getDocument: (id) => apiFetch<DocumentInfo>(`/api/documents/${id}`),

  async relayout() {
    const { job_id } = await apiFetch<{ job_id: number }>("/api/galaxy/relayout", { method: "POST" });
    for (let i = 0; i < 120; i++) {
      const job = await apiFetch<JobResponse>(`/api/jobs/${job_id}`);
      if (job.status === "done") return;
      if (job.status === "failed") throw new Error("relayout failed");
      await sleep(1000);
    }
    throw new Error("relayout timed out");
  },
};

/** ?demo=N 용. 서버 없이 가짜 별 N개로 돈다. 가짜 자료는 한 번만 만들어 같은 별을 돌려준다. */
export function createDemoApi(count: number): GalaxyApi {
  const galaxy = generateFakeGalaxy(count, { now: Math.floor(Date.now() / 86_400_000) * 86_400_000 });
  return {
    getGalaxy: async () => galaxy,
    search: async (q) => fakeSearch(galaxy, q),
    getDocument: async (id) => {
      const star = galaxy.stars.find((s) => s.document_id === id);
      return {
        id,
        title: star?.title ?? "",
        summary: null,
        status: star?.status ?? "done",
        status_detail: null,
      };
    },
    relayout: async () => undefined,
  };
}
