// 범례 접기(전체 구조·Yggdrasil Diff 두 화면 모두): 버튼으로 접고 펼치고, 화면마다 따로 기억한다.
import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";
import { Legend as GalaxyLegend } from "../src/galaxy/ui/Legend";
import { Legend as YggLegend } from "../src/yggdrasil/ui/Legend";
import { readCollapsed, saveCollapsed } from "../src/shared/collapsePref";
import ko from "../src/locales/ko/common.json";

beforeEach(() => {
  try {
    window.localStorage.clear();
  } catch {
    // 저장소가 없어도 시험은 돈다
  }
});

const entries = [{ key: "c1", categoryId: 1, categoryIds: new Set([1]), name: "Science", colorIndex: 0, count: 3 }];
function renderGalaxy() {
  return render(<GalaxyLegend entries={entries} hidden={new Set()} onEnter={() => {}} onToggleHidden={() => {}} direct={null} />);
}

describe("collapse preference", () => {
  it("reads false by default and keeps each key separately", () => {
    expect(readCollapsed("a")).toBe(false);
    saveCollapsed("a", true);
    expect(readCollapsed("a")).toBe(true);
    expect(readCollapsed("b")).toBe(false);
    saveCollapsed("a", false);
    expect(readCollapsed("a")).toBe(false);
  });

  it("does not throw when storage is unavailable", () => {
    const broken = {
      getItem: () => {
        throw new Error("denied");
      },
      setItem: () => {
        throw new Error("denied");
      },
    };
    expect(readCollapsed("a", broken)).toBe(false);
    expect(() => saveCollapsed("a", true, broken)).not.toThrow();
  });
});

describe("전체 구조 범례 접기", () => {
  it("버튼으로 접으면 제목만 남고, 다시 누르면 펼쳐진다", async () => {
    renderGalaxy();
    const region = screen.getByRole("region", { name: ko.galaxy.legend.title });
    const toggle = within(region).getByRole("button", { name: ko.legendToggle.collapse });
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    const body = document.getElementById(toggle.getAttribute("aria-controls")!)!;
    expect(body).toBeVisible();
    expect(within(region).getByRole("button", { name: /Science 안으로/ })).toBeInTheDocument();

    await userEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(toggle).toHaveAccessibleName(ko.legendToggle.expand);
    expect(body).not.toBeVisible();
    expect(within(region).queryByRole("button", { name: /Science 안으로/ })).toBeNull();
    expect(region).toHaveTextContent(ko.galaxy.legend.title);

    await userEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(body).toBeVisible();
  });

  it("키보드(Enter·Space)로도 접고 펼친다", async () => {
    renderGalaxy();
    const toggle = screen.getByRole("button", { name: ko.legendToggle.collapse });
    toggle.focus();
    await userEvent.keyboard("{Enter}");
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    await userEvent.keyboard(" ");
    expect(toggle).toHaveAttribute("aria-expanded", "true");
  });

  it("접은 상태를 기억해 새로 그려도 접혀 있다", () => {
    const first = renderGalaxy();
    fireEvent.click(screen.getByRole("button", { name: ko.legendToggle.collapse }));
    first.unmount();
    renderGalaxy();
    expect(screen.getByRole("button", { name: ko.legendToggle.expand })).toHaveAttribute("aria-expanded", "false");
  });
});

describe("Yggdrasil Diff 범례 접기", () => {
  it("버튼으로 접고 펼치며, 전체 구조와 따로 기억한다", async () => {
    const first = render(<YggLegend />);
    const toggle = screen.getByRole("button", { name: ko.legendToggle.collapse });
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("list", { name: ko.yggdrasil.legend.title })).toBeInTheDocument();
    await userEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("list", { name: ko.yggdrasil.legend.title })).toBeNull();
    expect(toggle).toHaveTextContent(ko.yggdrasil.legend.title);
    first.unmount();

    render(<YggLegend />);
    expect(screen.getByRole("button", { name: ko.legendToggle.expand })).toHaveAttribute("aria-expanded", "false");
    // 다른 화면의 범례는 펼쳐진 채다
    const g = renderGalaxy();
    expect(within(g.container).getByRole("button", { name: ko.legendToggle.collapse })).toHaveAttribute("aria-expanded", "true");
  });
});
