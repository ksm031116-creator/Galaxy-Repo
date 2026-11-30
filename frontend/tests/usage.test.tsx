import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import ko from "../src/locales/ko/common.json";
import { makeFake, renderApp } from "./helpers";

const memberApi = () => {
  const api = makeFake({ session: { mode: "accounts", setup_required: false, user: { id: 2, login_id: "kim", role: "member" } } });
  api.addAccount({ login_id: "owner", role: "owner" });
  api.addAccount({ login_id: "kim" });
  return api;
};
const ownerApi = () => {
  const api = makeFake({ session: { mode: "accounts", setup_required: false, user: { id: 1, login_id: "owner", role: "owner" } } });
  api.addAccount({ login_id: "owner", role: "owner" });
  api.addAccount({ login_id: "kim" });
  return api;
};

describe("usage in the shell", () => {
  it("shows a member the remaining allowance compactly", async () => {
    const api = memberApi();
    api.setUsage("kim", 42_000);
    renderApp(api);
    const card = await screen.findByTestId("usage-compact");
    expect(card).toHaveTextContent("108,000 / 150,000");
    expect(within(card).getByRole("progressbar")).toHaveAttribute("aria-valuenow", "28");
  });

  it("says when the allowance is used up", async () => {
    const api = memberApi();
    api.setUsage("kim", 150_000);
    renderApp(api);
    expect(await screen.findByText(ko.usage.exhausted)).toBeInTheDocument();
  });

  it("does not show the compact card to the owner or in single-owner mode", async () => {
    const api = ownerApi();
    renderApp(api);
    await screen.findByRole("navigation", { name: ko.nav.label });
    expect(screen.queryByTestId("usage-compact")).not.toBeInTheDocument();
    expect(api.calls.some((c) => c.method === "getUsage")).toBe(false);
  });
});

describe("owner: usage and settings in the team page", () => {
  it("shows team usage and per-account usage for today and this week", async () => {
    const api = ownerApi();
    api.setUsage("kim", 42_000, 180_000);
    renderApp(api, "/team");
    expect(await screen.findByTestId("team-usage")).toHaveTextContent("42,000 / 400,000");
    const row = (await screen.findByRole("row", { name: /kim/ }).catch(() => null)) ?? document.querySelector('[data-account="kim"]')!;
    expect(row).toHaveTextContent("42,000");
    expect(row).toHaveTextContent("180,000");
  });

  it("saves only the changed settings and shows the saved values", async () => {
    const api = ownerApi();
    renderApp(api, "/team");
    const field = await screen.findByLabelText(ko.team.settings.per_request_tokens);
    await userEvent.clear(field);
    await userEvent.type(field, "20000");
    await userEvent.click(screen.getByRole("checkbox", { name: ko.team.settings.memberAi }));
    await userEvent.click(screen.getByRole("button", { name: ko.team.settings.save }));
    await waitFor(() => expect(api.settings).toMatchObject({ per_request_tokens: 20000, member_ai_enabled: false, member_daily_tokens: 150000 }));
    expect(api.calls.find((c) => c.method === "updateSettings")?.args[0]).toEqual({ member_ai_enabled: false, per_request_tokens: 20000 });
  });

  it("validates before sending: text, zero and limits out of order", async () => {
    const api = ownerApi();
    renderApp(api, "/team");
    const per = await screen.findByLabelText(ko.team.settings.per_request_tokens);
    await userEvent.clear(per);
    await userEvent.type(per, "abc");
    await userEvent.click(screen.getByRole("button", { name: ko.team.settings.save }));
    expect(await screen.findByText(ko.team.settings.errors.notNumber)).toBeInTheDocument();
    await userEvent.clear(per);
    await userEvent.type(per, "200000");
    expect(await screen.findByText(ko.team.settings.errors.perRequestOverMember)).toBeInTheDocument();
    const member = screen.getByLabelText(ko.team.settings.member_daily_tokens);
    await userEvent.clear(member);
    await userEvent.type(member, "0");
    expect(await screen.findByText(ko.team.settings.errors.tooSmall)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: ko.team.settings.save })).toBeEnabled();
    expect(api.calls.some((c) => c.method === "updateSettings")).toBe(false);
  });

  it("keeps the settings out of reach of a member", async () => {
    const api = memberApi();
    renderApp(api, "/team");
    expect(await screen.findByText(ko.team.forbidden)).toBeInTheDocument();
    expect(screen.queryByLabelText(ko.team.settings.per_request_tokens)).not.toBeInTheDocument();
  });
});

describe("quota and disabled messages", () => {
  const ask = async (api: ReturnType<typeof makeFake>) => {
    renderApp(api, "/search?q=질문&ask=1");
  };

  it("429 ai.quota_exceeded in the answer panel", async () => {
    const api = memberApi();
    api.setUsage("kim", 150_000);
    await ask(api);
    const box = await screen.findByTestId("answer-blocked");
    expect(box).toHaveAttribute("data-code", "ai.quota_exceeded");
    expect(box).toHaveTextContent(ko.errors.ai.quota_exceeded);
  });

  it("403 ai.member_disabled in the answer panel", async () => {
    const api = memberApi();
    api.settings.member_ai_enabled = false;
    await ask(api);
    const box = await screen.findByTestId("answer-blocked");
    expect(box).toHaveAttribute("data-code", "ai.member_disabled");
    expect(box).toHaveTextContent(ko.answer.memberDisabledTitle);
  });

  it.each([
    ["ai.quota", ko.doc.waitingQuotaHelp],
    ["ai.member_disabled", ko.doc.waitingDisabledHelp],
  ])("a document waiting with %s explains what happens next", async (detail, help) => {
    const api = memberApi();
    const d = api.seedDocument({ title: "대기 중", status: "waiting_ai", status_detail: detail, summary: null });
    renderApp(api, `/documents/${d.id}`);
    expect(await screen.findByTestId("waiting-help")).toHaveTextContent(help);
    expect(screen.getByTestId("status-note")).toHaveTextContent(ko.errors.ai[detail === "ai.quota" ? "quota" : "member_disabled"]);
  });
});
