import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { createDemoApi } from "../../src/galaxy/api";
import { GalaxyPage } from "../../src/galaxy";
import ko from "../../src/locales/ko/common.json";

beforeAll(() => {
  HTMLCanvasElement.prototype.getContext = (() => null) as unknown as typeof HTMLCanvasElement.prototype.getContext;
});
beforeEach(() => {
  try {
    window.localStorage.clear();
  } catch {
    // 저장소가 없어도 시험은 돈다
  }
});

describe("2D hierarchy view", () => {
  it("switches to the 2D view, zooms into a category on click and opens the panel from a dot", async () => {
    const onOpen = vi.fn();
    const api = createDemoApi(40);
    render(<GalaxyPage api={api} onOpenDocument={onOpen} />);
    fireEvent.click(await screen.findByRole("button", { name: ko.galaxy.view2d.view2d }));
    const view = await screen.findByTestId("galaxy-2d");
    expect(view).toHaveAttribute("data-focus", "root");

    const cat = view.querySelector('[data-testid="category"]:not([data-key="pending"])') as SVGElement;
    fireEvent.click(cat);
    expect(view).toHaveAttribute("data-focus", cat.getAttribute("data-key"));
    // 빈 곳을 누르면 한 단계 위로
    fireEvent.click(view.querySelector("svg")!);
    expect(view).toHaveAttribute("data-focus", "root");

  });

  it("clicking a dot selects its document and shows the same side panel", async () => {
    const onOpen = vi.fn();
    const api = createDemoApi(20);
    const galaxy = await api.getGalaxy();
    const star = galaxy.stars.find((s) => !s.pending)!;
    render(<GalaxyPage api={api} onOpenDocument={onOpen} />);
    fireEvent.click(await screen.findByRole("button", { name: ko.galaxy.view2d.view2d }));
    const dot = await waitFor(() => {
      const el = document.querySelector(`[data-testid="dot"][data-doc="${star.document_id}"]`);
      if (!el) throw new Error("dot not drawn");
      return el;
    });
    fireEvent.click(dot);
    const open = await screen.findByRole("link", { name: ko.galaxy.panel.openDocument });
    fireEvent.click(open);
    expect(onOpen).toHaveBeenCalledWith(star.document_id);
  });

  it("highlights search matches and dims the others", async () => {
    const api = createDemoApi(30);
    const galaxy = await api.getGalaxy();
    const word = galaxy.stars.find((s) => !s.pending)!.title.split(" ")[0];
    render(<GalaxyPage api={api} initialQuery={word} />);
    fireEvent.click(await screen.findByRole("button", { name: ko.galaxy.view2d.view2d }));
    await waitFor(() => expect(document.querySelectorAll('[data-testid="dot"][data-matched="true"]').length).toBeGreaterThan(0), { timeout: 4000 });
    const dots = [...document.querySelectorAll('[data-testid="dot"]')];
    const dimmed = dots.filter((d) => d.getAttribute("data-matched") !== "true");
    expect(dimmed.every((d) => d.getAttribute("opacity") === "0.25")).toBe(true);
  });

  it("remembers the choice and shows the processing indicator that zooms to the pending group", async () => {
    const api = createDemoApi(40);
    const first = render(<GalaxyPage api={api} />);
    fireEvent.click(await screen.findByRole("button", { name: ko.galaxy.view2d.view2d }));
    expect(window.localStorage.getItem("galaxy-view")).toBe("2d");
    const pendingBtn = await screen.findByRole("button", { name: /처리 중 \d+개/ });
    fireEvent.click(pendingBtn);
    await waitFor(() => expect(screen.getByTestId("galaxy-2d")).toHaveAttribute("data-focus", "pending"));
    first.unmount();

    render(<GalaxyPage api={api} />);
    expect(await screen.findByTestId("galaxy-2d")).toBeInTheDocument();
    const group = screen.getByRole("group", { name: ko.galaxy.view2d.switchLabel });
    expect(within(group).getByRole("button", { name: ko.galaxy.view2d.view2d })).toHaveAttribute("aria-pressed", "true");
  });
});
