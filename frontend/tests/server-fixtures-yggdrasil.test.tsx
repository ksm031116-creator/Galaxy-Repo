// Yggdrasil Diff 의 진짜 서버 응답(tests/fixtures/server/ygg_*.json, test_contract_fixtures.py 가 만든다)을
// 진짜 클라이언트(httpApi)와 화면에 그대로 먹이는 시험. server-fixtures.test.tsx 와 같은 방식이다.
import "./yggdrasil/slow";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import ko from "../src/locales/ko/common.json";
import { App } from "../src/app/App";
import { ApiError } from "../src/shared/api/client";
import { httpApi } from "../src/shared/api/http";
import type { Commit, YggDiff, YggStorage, YggTree } from "../src/shared/api/types";
import { formatBytes } from "../src/lib/format";
import i18n from "../src/shared/i18n";

const raw = import.meta.glob("./fixtures/server/*.json", { eager: true, import: "default" }) as Record<string, unknown>;
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const fx = (name: string): any => {
  const value = raw[`./fixtures/server/${name}.json`];
  if (value === undefined) throw new Error(`fixture ${name} is missing (scripts/test.sh record-fixtures)`);
  return value;
};
type Entry = { method: string; path: string; status: number };
const index = fx("_index") as Record<string, Entry>;

/** 저장된 응답을 (메서드, 경로) 로 내주는 가짜 fetch. 차이(diff)는 `to` 번호까지 봐서 고른다. */
function serve(names: string[], extra: Record<string, { status: number; body: unknown }> = {}) {
  const routes = new Map<string, { status: number; body: unknown }>(Object.entries(extra));
  for (const n of names) {
    const e = index[n];
    if (!e) throw new Error(`no index entry for ${n}`);
    const u = new URL(e.path, "http://localhost");
    const key = u.pathname === "/api/yggdrasil/diff" ? `${e.method} ${u.pathname}?to=${u.searchParams.get("to")}` : `${e.method} ${u.pathname}`;
    routes.set(key, { status: e.status, body: raw[`./fixtures/server/${n}.json`] });
  }
  const calls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = new URL(String(input), "http://localhost");
      const method = (init?.method ?? "GET").toUpperCase();
      const key = url.pathname === "/api/yggdrasil/diff" ? `${method} ${url.pathname}?to=${url.searchParams.get("to")}` : `${method} ${url.pathname}`;
      calls.push(key);
      const route = routes.get(key);
      if (!route) return new Response(JSON.stringify({ error: { code: "request.not_found", detail: {} } }), { status: 404 });
      return new Response(JSON.stringify(route.body), { status: route.status, headers: { "content-type": "application/json" } });
    }),
  );
  return { calls };
}

const SHELL = ["session", "status"];
const PAGE = [...SHELL, "ygg_tree", "ygg_log", "ygg_storage"];

const RECT = { left: 0, top: 0, width: 800, height: 600, right: 800, bottom: 600, x: 0, y: 0, toJSON: () => ({}) };
beforeEach(() => {
  try {
    localStorage.clear();
  } catch {
    /* ignore */
  }
  const ctx = new Proxy({}, { get: (_t, p) => (p === "createRadialGradient" ? () => ({ addColorStop() {} }) : () => {}), set: () => true });
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(ctx as unknown as CanvasRenderingContext2D);
  vi.spyOn(HTMLCanvasElement.prototype, "getBoundingClientRect").mockReturnValue(RECT as DOMRect);
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

function open(path: string) {
  return render(<App api={httpApi} initialPath={path} />);
}
const commitsOf = (): Commit[] => (fx("ygg_log_document").items as Commit[]);
const head = () => commitsOf().find((c) => c.is_head)!;
const before = (id: string) => commitsOf().find((c) => c.id === id)!;
const diffName = (action: string) => `ygg_diff_${action}`;
const go = (c: Commit) => `/yggdrasil?doc=${c.document_id}&commit=${c.id}`;

describe("Yggdrasil responses match the client types", () => {
  it("commit, tree, diff and storage keys are exactly what the types list", async () => {
    const keys = (v: unknown) => Object.keys(v as object).sort();
    const COMMIT = ["action", "actor", "added_lines", "at", "document_id", "document_language", "document_title", "fields", "has_original", "id", "is_head", "note", "recorded_at", "removed_lines", "restore_version_no", "seq", "version_no"];
    serve(["ygg_tree", "ygg_log", "ygg_storage"]);
    const tree: YggTree = await httpApi.getYggTree();
    expect(keys(tree)).toEqual(["branches", "generated_at", "shown_documents", "storage", "total_documents"]);
    const doc = tree.branches.flatMap((b) => b.documents).find((d) => d.document.id === commitsOf()[0].document_id)!;
    expect(keys(doc)).toEqual(["commits", "document", "total_commits"]);
    expect(keys(doc.document)).toEqual(["category_path", "id", "kind", "language", "title"]);
    expect(keys(doc.commits[0])).toEqual(COMMIT);
    const storage: YggStorage = await httpApi.getYggStorage();
    expect(keys(storage)).toEqual(["deduplicated", "delta_objects", "full_objects", "objects", "originals", "raw_bytes", "saved_ratio", "stored_bytes"]);
    expect(keys(storage.originals)).toEqual(["bytes", "files"]);
    const log = await httpApi.getYggLog();
    expect(keys(log)).toEqual(["items", "next_cursor"]);
    for (const c of log.items) expect(keys(c)).toEqual(COMMIT);
    for (const n of ["edited", "revision", "analyzed", "head"]) {
      const d = fx(diffName(n)) as YggDiff;
      expect(keys(d), n).toEqual(["body", "document_id", "fields", "from", "to"]);
      expect(keys(d.body), n).toEqual(["added", "comparable", "hunks", "new_total_lines", "old_total_lines", "removed", "truncated"]);
      expect(keys(d.to), n).toEqual(COMMIT);
      for (const h of d.body.hunks) {
        expect(keys(h)).toEqual(["lines", "new_lines", "new_start", "old_lines", "old_start"]);
        for (const l of h.lines) expect(keys(l)).toEqual(["new_no", "old_no", "op", "text"]);
      }
    }
    // 코드 파일 자료라서 언어 이름이 null 이 아니다
    expect(doc.document.language).toBe("python");
    expect(commitsOf().every((c) => c.document_language === "python")).toBe(true);
  });
});

describe("screens render the recorded Yggdrasil responses", () => {
  it("the change list shows the 7-letter commit number and +N −M", async () => {
    serve(PAGE);
    open("/yggdrasil");
    const list = await screen.findByRole("list", { name: ko.yggdrasil.log.listLabel });
    const edited = commitsOf().find((c) => c.action === "edited")!;
    const row = (await within(list).findByRole("button", { name: new RegExp(edited.id) })) as HTMLElement;
    expect(edited.id).toHaveLength(7);
    expect(row).toHaveTextContent(`+${edited.added_lines}`);
    expect(row).toHaveTextContent(`−${edited.removed_lines}`);
    const rev = commitsOf().find((c) => c.action === "revision_uploaded")!;
    const revRow = list.querySelector(`[data-commit="${rev.id}"]`)!;
    expect(revRow).toHaveTextContent(`+${rev.added_lines} −${rev.removed_lines}`);
    // 서버의 필드 이름이 아니라 화면 문구로 보인다
    expect(revRow.textContent).not.toContain("body_markdown");
    expect(revRow).toHaveTextContent(ko.yggdrasil.field.original);
  });

  it("the diff of a human edit shows − and + lines and the title before → after", async () => {
    const c = fx(diffName("edited")).to as Commit;
    serve([...PAGE, diffName("edited")]);
    open(go(c));
    const view = await screen.findByTestId("ygg-diff-view");
    const d = fx(diffName("edited")) as YggDiff;
    const ops = d.body.hunks.flatMap((h) => h.lines);
    const del = ops.filter((l) => l.op === "-");
    const add = ops.filter((l) => l.op === "+");
    expect(del.length).toBeGreaterThan(0);
    expect(add.length).toBeGreaterThan(0);
    const minus = Array.from(view.querySelectorAll('[data-op="-"]')).map((e) => e.textContent ?? "");
    const plus = Array.from(view.querySelectorAll('[data-op="+"]')).map((e) => e.textContent ?? "");
    expect(minus).toHaveLength(del.length);
    expect(plus).toHaveLength(add.length);
    expect(minus.some((t) => t.includes("−") && t.includes(del[0].text.trim()))).toBe(true);
    expect(plus.some((t) => t.includes("+") && t.includes(add[0].text.trim()))).toBe(true);
    expect(view).toHaveTextContent(`+${d.body.added} −${d.body.removed}`);
    const title = d.fields.find((f) => f.field === "title")!;
    const item = view.querySelector('[data-field="title"]')!;
    expect(item).toHaveTextContent(String(title.before));
    expect(item).toHaveTextContent("→");
    expect(item).toHaveTextContent(String(title.after));
  });

  it("the diff of a new revision shows the original as name · size · fingerprint", async () => {
    const c = fx(diffName("revision")).to as Commit;
    serve([...PAGE, diffName("revision")]);
    open(go(c));
    const view = await screen.findByTestId("ygg-diff-view");
    const f = (fx(diffName("revision")) as YggDiff).fields.find((x) => x.field === "original")!;
    const b = f.before as { name: string; size_bytes: number; hash: string };
    const a = f.after as { name: string; size_bytes: number; hash: string };
    const item = view.querySelector('[data-field="original"]')!;
    expect(item).toHaveTextContent(`${b.name} · ${formatBytes(b.size_bytes)} · ${b.hash}`);
    expect(item).toHaveTextContent(`${a.name} · ${formatBytes(a.size_bytes)} · ${a.hash}`);
    expect(item.textContent).not.toContain("[object");
  });

  it("the diff of an AI organising change shows the category path and keywords, and no body change", async () => {
    const c = fx(diffName("analyzed")).to as Commit;
    serve([...PAGE, diffName("analyzed")]);
    open(go(c));
    const view = await screen.findByTestId("ygg-diff-view");
    const d = fx(diffName("analyzed")) as YggDiff;
    const cat = d.fields.find((x) => x.field === "category")!;
    expect(view.querySelector('[data-field="category"]')).toHaveTextContent((cat.after as string[]).join(" › "));
    const kw = d.fields.find((x) => x.field === "keywords")!;
    expect(view.querySelector('[data-field="keywords"]')).toHaveTextContent((kw.after as string[]).join(", "));
    expect(d.body.hunks).toEqual([]);
    expect(screen.getByText(ko.yggdrasil.diff.noBodyChange)).toBeInTheDocument();
    expect(view.querySelector("[data-field='body_markdown']")).toBeNull();
  });

  it("the restore button is missing on HEAD and present on the change before it", async () => {
    const h = head();
    expect(h.restore_version_no).toBeNull();
    serve([...PAGE, diffName("head")]);
    open(go(h));
    await screen.findByTestId("ygg-diff-view");
    expect(screen.getByTestId("ygg-diffpanel")).toHaveTextContent("HEAD");
    expect(screen.queryByRole("button", { name: ko.yggdrasil.restore.button })).toBeNull();
  });

  it("the restore button shows on a change that is not HEAD", async () => {
    const c = before(commitsOf().find((x) => x.action === "edited")!.id);
    expect(c.restore_version_no).not.toBeNull();
    serve([...PAGE, diffName("edited")]);
    open(go(c));
    await screen.findByTestId("ygg-diff-view");
    expect(await screen.findByRole("button", { name: ko.yggdrasil.restore.button })).toBeInTheDocument();
  });

  it("the storage card shows the recorded numbers", async () => {
    serve(PAGE);
    open("/yggdrasil");
    const card = await screen.findByTestId("ygg-storage");
    const s = fx("ygg_storage") as YggStorage;
    expect(card).toHaveTextContent(formatBytes(s.raw_bytes));
    expect(card).toHaveTextContent(formatBytes(s.stored_bytes));
    expect(card).toHaveTextContent(`${Math.round(s.saved_ratio * 100)}%`);
    expect(card).toHaveTextContent(`${s.objects}개 (전체본 ${s.full_objects}, 차이 ${s.delta_objects})`);
    expect(card).toHaveTextContent(String(s.deduplicated));
    expect(fx("ygg_tree").storage).toEqual(s);
  });

  it("404 commit.not_found reads as a sentence on the diff panel", async () => {
    const real = commitsOf()[0];
    serve([...PAGE], { "GET /api/yggdrasil/diff?to=0000000": { status: index.ygg_error_commit_not_found.status, body: fx("ygg_error_commit_not_found") } });
    open(`/yggdrasil?doc=${real.document_id}&commit=0000000`);
    const alert = await screen.findByText(ko.errors.commit.not_found);
    expect(alert.textContent).not.toContain("commit.not_found");
  });

  it("409 revision.unchanged reads as a sentence after uploading the same file", async () => {
    const doc = fx("ygg_revision");
    const err = await (async () => {
      serve(["ygg_error_revision_unchanged"]);
      return httpApi.uploadRevision(doc.id, new File(["x"], "greet.py")).catch((e: unknown) => e);
    })();
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).status).toBe(409);
    expect((err as ApiError).code).toBe("revision.unchanged");
    vi.unstubAllGlobals();

    serve([...SHELL, "ygg_error_revision_unchanged"], {
      [`GET /api/documents/${doc.id}`]: { status: 200, body: doc },
    });
    open(`/documents/${doc.id}`);
    const input = await screen.findByTestId("revision-input");
    await userEvent.upload(input, new File(["x"], "greet.py"));
    const out = await screen.findByTestId("revision-outcome");
    await waitFor(() => expect(out).toHaveTextContent(ko.yggdrasil.revision.unchanged));
    expect(out.textContent).not.toContain("revision.unchanged");
    expect(i18n.exists("errors.revision.unchanged")).toBe(true);
  });

  it("a successful new revision answers with the document detail of the same document", async () => {
    const doc = fx("ygg_revision");
    expect(index.ygg_revision.status).toBe(200);
    expect(doc.kind).toBe("file");
    expect(doc.original_name).toBe("greet.py");
    serve(["ygg_revision"]);
    const got = await httpApi.uploadRevision(doc.id, new File(["x"], "greet.py"));
    expect(got.id).toBe(doc.id);
  });
});
