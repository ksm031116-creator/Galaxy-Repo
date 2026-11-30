import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import ko from "../src/locales/ko/common.json";
import { makeFake, renderApp } from "./helpers";

describe("app shell", () => {
  it("has the navigation with the galaxy link, and a generic page behind screens that are not built yet", async () => {
    renderApp(makeFake());
    const nav = await screen.findByRole("navigation", { name: ko.nav.label });
    const galaxy = Array.from(nav.querySelectorAll("a")).find((a) => a.textContent === ko.nav.galaxy)!;
    expect(galaxy).toHaveAttribute("href", "/galaxy");
    const categories = Array.from(nav.querySelectorAll("a")).find((a) => a.textContent === ko.nav.categories)!;
    await userEvent.click(categories);
    expect(await screen.findByText(ko.nav.comingSoon)).toBeInTheDocument();
  });

  it("works in single_owner mode and shows the signed-in account", async () => {
    renderApp(makeFake());
    expect(await screen.findByText(ko.session.user.replace("{{id}}", "owner"))).toBeInTheDocument();
    expect(await screen.findByText(ko.home.recent.emptyTitle)).toBeInTheDocument();
  });

  it("shows a sign-in notice instead of the screens in accounts mode without a user", async () => {
    renderApp(makeFake({ session: { mode: "accounts", setup_required: false, user: null } }));
    expect(await screen.findByText(ko.session.loginRequired)).toBeInTheDocument();
  });

  it("shows a setup notice when first-time setup is required", async () => {
    renderApp(makeFake({ session: { mode: "accounts", setup_required: true, user: null } }));
    expect(await screen.findByText(ko.session.setupRequired)).toBeInTheDocument();
  });

  it("shows the processing count from /api/status", async () => {
    const api = makeFake();
    api.seedDocument({ title: "a", status: "converting" });
    api.seedDocument({ title: "b", status: "queued" });
    renderApp(api);
    expect(await screen.findByText(ko.topbar.processing.replace("{{count}}", "2"))).toBeInTheDocument();
  });

  it("opens the command palette with Ctrl+K and offers asking the AI for a sentence", async () => {
    const api = makeFake();
    api.seedDocument({ title: "최근 자료", body_markdown: "가나다" });
    renderApp(api);
    await screen.findByText(ko.home.recent.emptyTitle).catch(() => undefined);
    await userEvent.keyboard("{Control>}k{/Control}");
    const input = await screen.findByPlaceholderText(ko.palette.placeholder);
    expect(await screen.findByText("최근 자료", { selector: "span" })).toBeInTheDocument();
    await userEvent.type(input, "가나다");
    expect(await screen.findByText(ko.palette.askAi.replace("{{query}}", "가나다"))).toBeInTheDocument();
    await userEvent.keyboard("{Enter}");
    expect(await screen.findByRole("region", { name: ko.answer.title })).toBeInTheDocument();
    expect(api.calls.some((c) => c.method === "requestAnswer")).toBe(true);
  });

  it("every icon-only or labelled control has an accessible name (spot check)", async () => {
    renderApp(makeFake());
    await screen.findByText(ko.home.recent.emptyTitle);
    for (const b of screen.getAllByRole("button")) {
      expect((b.textContent ?? "").trim() || b.getAttribute("aria-label")).toBeTruthy();
    }
    for (const i of screen.getAllByRole("textbox")) {
      expect(i).toHaveAccessibleName();
    }
  });
});
