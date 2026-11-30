import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { ApiError } from "../src/shared/api/client";
import ko from "../src/locales/ko/common.json";
import { makeFake, renderApp } from "./helpers";

const accounts = (setup = false) => makeFake({ session: { mode: "accounts", setup_required: setup, user: null } });

async function logIn(id: string, password: string) {
  await userEvent.type(await screen.findByLabelText(ko.signin.id), id);
  await userEvent.type(screen.getByLabelText(ko.signin.password), password);
  await userEvent.click(screen.getByRole("button", { name: ko.signin.login.submit }));
}

describe("first-run setup", () => {
  it("rejects a wrong code with setup.bad_code", async () => {
    renderApp(accounts(true));
    await userEvent.type(await screen.findByLabelText(ko.signin.setup.code), "nope");
    await userEvent.type(screen.getByLabelText(ko.signin.password), "long-enough");
    await userEvent.click(screen.getByRole("button", { name: ko.signin.setup.submit }));
    expect(await screen.findByText(ko.errors.setup.bad_code)).toBeInTheDocument();
  });

  it("enforces the 8-character rule without sending the request (password.too_short)", async () => {
    const api = accounts(true);
    renderApp(api);
    await userEvent.type(await screen.findByLabelText(ko.signin.setup.code), "SETUP-CODE");
    await userEvent.type(screen.getByLabelText(ko.signin.password), "1234567");
    await userEvent.click(screen.getByRole("button", { name: ko.signin.setup.submit }));
    expect(await screen.findByText(ko.errors.password.too_short)).toBeInTheDocument();
    expect(api.calls.some((c) => c.method === "setup")).toBe(false);
  });

  it("shows the server's password.too_short answer too", async () => {
    const api = accounts(true);
    api.failNext = { method: "setup", error: new ApiError(400, "password.too_short") };
    renderApp(api);
    await userEvent.type(await screen.findByLabelText(ko.signin.setup.code), "SETUP-CODE");
    await userEvent.type(screen.getByLabelText(ko.signin.password), "12345678");
    await userEvent.click(screen.getByRole("button", { name: ko.signin.setup.submit }));
    expect(await screen.findByText(ko.errors.password.too_short)).toBeInTheDocument();
  });

  it("shows the owner ID the server announced instead of assuming one", async () => {
    const api = makeFake({ session: { mode: "accounts", setup_required: true, setup_owner_login_id: "boss", user: null } });
    renderApp(api);
    expect(await screen.findByTestId("setup-owner")).toHaveTextContent(ko.signin.setup.ownerId.replace("{{id}}", "boss"));
  });

  it("is logged in by the server after setup: the app opens without a login step", async () => {
    const api = makeFake({ session: { mode: "accounts", setup_required: true, setup_owner_login_id: "boss", user: null } });
    renderApp(api);
    await userEvent.type(await screen.findByLabelText(ko.signin.setup.code), "SETUP-CODE");
    await userEvent.type(screen.getByLabelText(ko.signin.password), "12345678");
    await userEvent.click(screen.getByRole("button", { name: ko.signin.setup.submit }));
    expect(await screen.findByRole("navigation", { name: ko.nav.label })).toBeInTheDocument();
    expect(screen.getByText(ko.session.user.replace("{{id}}", "boss"))).toBeInTheDocument();
  });
});

describe("login", () => {
  it.each([
    ["ghost", "pw-12345", "bad_credentials"],
    ["rej", "pw-12345", "rejected"],
    ["lock", "pw-12345", "locked"],
  ])("shows the message for %s (auth.%s)", async (id, pw, code) => {
    const api = accounts();
    api.addAccount({ login_id: "rej", password: "pw-12345", status: "rejected" });
    api.addAccount({ login_id: "lock", password: "pw-12345", status: "suspended" });
    renderApp(api);
    await logIn(id, pw);
    expect(await screen.findByText(ko.errors.auth[code as "rejected"])).toBeInTheDocument();
  });

  it("a pending account sees the waiting screen and can go back", async () => {
    const api = accounts();
    api.addAccount({ login_id: "wait", password: "pw-12345", status: "pending" });
    renderApp(api);
    await logIn("wait", "pw-12345");
    expect(await screen.findByRole("heading", { name: ko.signin.pending.title })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: ko.signin.pending.back }));
    expect(await screen.findByRole("heading", { name: ko.signin.login.title })).toBeInTheDocument();
  });

  it("returns to the page that was asked for after logging in", async () => {
    const api = accounts();
    api.addAccount({ login_id: "kim", password: "pw-12345", status: "approved" });
    const doc = api.seedDocument({ title: "처음 가려던 자료" });
    renderApp(api, `/documents/${doc.id}`);
    await screen.findByLabelText(ko.signin.id);
    expect(screen.queryByRole("navigation", { name: ko.nav.label })).not.toBeInTheDocument();
    await logIn("kim", "pw-12345");
    expect((await screen.findAllByRole("heading", { level: 1, name: "처음 가려던 자료" })).length).toBeGreaterThan(0);
    expect(await screen.findByText(ko.session.user.replace("{{id}}", "kim"))).toBeInTheDocument();
  });

  it("logs out from the shell and shows the login screen again", async () => {
    const api = accounts();
    api.addAccount({ login_id: "kim", password: "pw-12345", status: "approved" });
    renderApp(api);
    await logIn("kim", "pw-12345");
    await userEvent.click(await screen.findByRole("button", { name: ko.session.logout }));
    expect(await screen.findByRole("heading", { name: ko.signin.login.title })).toBeInTheDocument();
  });
});

describe("sign-up request", () => {
  async function openRegister() {
    await userEvent.click(await screen.findByRole("button", { name: ko.signin.login.toRegister }));
  }
  async function fill(id: string, pw: string) {
    await userEvent.type(screen.getByLabelText(ko.signin.id), id);
    await userEvent.type(screen.getByLabelText(ko.signin.password), pw);
    await userEvent.click(screen.getByRole("button", { name: ko.signin.register.submit }));
  }

  it("sends the request and then waits for approval", async () => {
    const api = accounts();
    renderApp(api);
    await openRegister();
    await fill("newbie", "12345678");
    expect(await screen.findByRole("heading", { name: ko.signin.pending.title })).toBeInTheDocument();
    expect(api.accounts.find((a) => a.login_id === "newbie")?.status).toBe("pending");
  });

  it("reports a taken ID (auth.id_taken)", async () => {
    const api = accounts();
    api.addAccount({ login_id: "taken" });
    renderApp(api);
    await openRegister();
    await fill("taken", "12345678");
    expect(await screen.findByText(ko.errors.auth.id_taken)).toBeInTheDocument();
  });

  it("reports throttling (auth.too_many_requests)", async () => {
    const api = accounts();
    for (let i = 0; i < 5; i++) await api.register({ login_id: `u${i}`, password: "12345678" });
    renderApp(api);
    await openRegister();
    await fill("more", "12345678");
    expect(await screen.findByText(ko.errors.auth.too_many_requests)).toBeInTheDocument();
  });

  it("checks the 8-character rule before sending", async () => {
    const api = accounts();
    renderApp(api);
    await openRegister();
    await fill("short", "1234567");
    expect(await screen.findByText(ko.errors.password.too_short)).toBeInTheDocument();
    expect(api.calls.some((c) => c.method === "register")).toBe(false);
  });
});

describe("single_owner mode", () => {
  it("never shows the account screens, logout or team link", async () => {
    renderApp(makeFake());
    await screen.findByRole("navigation", { name: ko.nav.label });
    expect(screen.queryByLabelText(ko.signin.password)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: ko.session.logout })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: ko.nav.team })).not.toBeInTheDocument();
  });
});
