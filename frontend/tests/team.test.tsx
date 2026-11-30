import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import ko from "../src/locales/ko/common.json";
import { makeFake, renderApp } from "./helpers";
import type { FakeApi } from "../src/shared/api/fake";

function team(role: "owner" | "member"): FakeApi {
  const api = makeFake({ session: { mode: "accounts", setup_required: false, user: { id: 1, login_id: role === "owner" ? "owner" : "kim", role } } });
  api.addAccount({ login_id: "owner", role: "owner", status: "approved" });
  api.addAccount({ login_id: "kim", role: "member", status: "approved" });
  api.addAccount({ login_id: "park", status: "pending" });
  api.addAccount({ login_id: "choi", status: "rejected" });
  api.addAccount({ login_id: "lee", status: "suspended" });
  return api;
}

describe("team management", () => {
  it("lists pending requests and the other accounts with status badges", async () => {
    renderApp(team("owner"), "/team");
    const pending = await screen.findByRole("list", { name: ko.team.pendingTitle });
    expect(within(pending).getByText("park")).toBeInTheDocument();
    expect(pending.querySelector('[data-status="pending"]')).toHaveTextContent(ko.team.status.pending);
    const table = screen.getByRole("table", { name: ko.team.accountsTitle });
    expect(within(table).getByText("choi").closest("tr")).toHaveTextContent(ko.team.status.rejected);
    expect(within(table).getByText("lee").closest("tr")).toHaveTextContent(ko.team.status.suspended);
    expect(within(table).getByText("owner").closest("tr")).toHaveTextContent(ko.team.role.owner);
  });

  it("approves a request and moves it to the account list", async () => {
    const api = team("owner");
    renderApp(api, "/team");
    await userEvent.click(await screen.findByRole("button", { name: `${ko.team.approve}: park` }));
    expect(await screen.findByText(ko.team.pendingEmpty)).toBeInTheDocument();
    expect(api.accounts.find((a) => a.login_id === "park")?.status).toBe("approved");
    expect(within(screen.getByRole("table", { name: ko.team.accountsTitle })).getByText("park").closest("tr")).toHaveTextContent(ko.team.status.approved);
  });

  it("rejects a request", async () => {
    const api = team("owner");
    renderApp(api, "/team");
    await userEvent.click(await screen.findByRole("button", { name: `${ko.team.reject}: park` }));
    expect(await screen.findByText(ko.team.pendingEmpty)).toBeInTheDocument();
    expect(api.accounts.find((a) => a.login_id === "park")?.status).toBe("rejected");
  });

  it("shows the team link only to the owner", async () => {
    const owner = renderApp(team("owner"));
    expect(await screen.findByRole("link", { name: ko.nav.team })).toHaveAttribute("href", "/team");
    owner.unmount();
    renderApp(team("member"));
    await screen.findByRole("navigation", { name: ko.nav.label });
    expect(screen.queryByRole("link", { name: ko.nav.team })).not.toBeInTheDocument();
  });

  it("tells a member who opens /team directly that it is owner-only, without asking the server", async () => {
    const api = team("member");
    renderApp(api, "/team");
    expect(await screen.findByText(ko.team.forbidden)).toBeInTheDocument();
    expect(api.calls.some((c) => c.method === "listAccounts")).toBe(false);
  });

  it("shows the same message when the server answers 403 auth.forbidden", async () => {
    const { ApiError } = await import("../src/shared/api/client");
    const api = team("owner");
    api.failNext = { method: "listAccounts", error: new ApiError(403, "auth.forbidden") };
    renderApp(api, "/team");
    expect(await screen.findByText(ko.team.forbidden)).toBeInTheDocument();
  });

  it("is not available in single_owner mode", async () => {
    renderApp(makeFake(), "/team");
    expect(await screen.findByText(ko.team.forbidden)).toBeInTheDocument();
  });
});
