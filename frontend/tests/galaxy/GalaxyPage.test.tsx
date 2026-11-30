import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeAll, describe, expect, it, vi } from "vitest";
import type { GalaxyApi } from "../../src/galaxy/api";
import { createDemoApi } from "../../src/galaxy/api";
import { GalaxyPage } from "../../src/galaxy";

beforeAll(() => {
  // jsdom 은 canvas 를 구현하지 않아 getContext 가 경고를 낸다. WebGL 이 없다는 뜻으로 null 을 돌려준다.
  HTMLCanvasElement.prototype.getContext = (() => null) as unknown as typeof HTMLCanvasElement.prototype.getContext;
});

// jsdom 에는 WebGL 이 없다. 그래서 이 화면은 대체 목록 보기로 열린다(FR40 대체 보기).
describe("GalaxyPage fallback list", () => {
  it("shows the no-WebGL notice and the items grouped by category", async () => {
    render(<GalaxyPage demo={40} />);
    expect(await screen.findByText("이 환경에서는 은하 보기를 쓸 수 없어요. 목록으로 볼게요.")).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: /항목 목록/ })).toBeInTheDocument();
    expect(screen.getAllByRole("button", { pressed: false }).length).toBeGreaterThan(10);
  });

  it("opens a document within two clicks: select a star, then the open button", async () => {
    const onOpen = vi.fn();
    const api = createDemoApi(30);
    const galaxy = await api.getGalaxy();
    const first = galaxy.stars.find((s) => !s.pending)!;
    render(<GalaxyPage api={api} onOpenDocument={onOpen} />);
    fireEvent.click(await screen.findByText(first.title, { exact: true }));
    const open = await screen.findByRole("link", { name: "문서 열기" });
    expect(open).toHaveAttribute("href", `/documents/${first.document_id}`);
    fireEvent.click(open);
    expect(onOpen).toHaveBeenCalledWith(first.document_id);
  });

  it("search narrows the list and says how many match; clearing restores it", async () => {
    const api = createDemoApi(60);
    const galaxy = await api.getGalaxy();
    const word = galaxy.stars[0].title.split(" ")[0];
    render(<GalaxyPage api={api} initialQuery={word} />);
    expect(await screen.findByText(/건 일치/, undefined, { timeout: 3000 })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "검색어 지우기" }));
    await waitFor(() => expect(screen.queryByText(/건 일치/)).not.toBeInTheDocument(), { timeout: 3000 });
  });

  it("shows an error with a retry button when the server fails", async () => {
    let calls = 0;
    const api: GalaxyApi = {
      ...createDemoApi(5),
      getGalaxy: async () => {
        calls++;
        if (calls === 1) throw new Error("boom");
        return createDemoApi(5).getGalaxy();
      },
    };
    render(<GalaxyPage api={api} />);
    fireEvent.click(await screen.findByRole("button", { name: "다시 시도" }));
    await waitFor(() => expect(screen.queryByText("은하를 불러오지 못했습니다")).not.toBeInTheDocument());
    expect(calls).toBe(2);
  });
});
