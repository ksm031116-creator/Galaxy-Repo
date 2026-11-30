import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import ko from "../src/locales/ko/common.json";
import { makeFake, renderApp } from "./helpers";

const session = (role: "owner" | "member") => ({ mode: "accounts" as const, setup_required: false, user: { id: role === "owner" ? 1 : 2, login_id: role === "owner" ? "owner" : "kim", role } });

describe("backups (owner only)", () => {
  it("shows an empty list and the restore note", async () => {
    const api = makeFake({ session: session("owner") });
    api.addAccount({ login_id: "owner", role: "owner" });
    renderApp(api, "/team");
    const box = await screen.findByTestId("backups");
    expect(await within(box).findByText(ko.backups.empty)).toBeInTheDocument();
    expect(box).toHaveTextContent(ko.backups.restoreNote);
  });

  it("lists existing backups with their size", async () => {
    const api = makeFake({ session: session("owner") });
    api.addAccount({ login_id: "owner", role: "owner" });
    api.backups.push({ name: "backup-20261201-0130.tar.gz", size_bytes: 2 * 1024 * 1024, created_at: "2026-12-01T01:30:00Z" });
    renderApp(api, "/team");
    const box = await screen.findByTestId("backups");
    expect(await within(box).findByText("backup-20261201-0130.tar.gz")).toBeInTheDocument();
    expect(box).toHaveTextContent("2");
  });

  it("starts a backup, polls the job, and shows the new backup when it is done", async () => {
    const api = makeFake({ session: session("owner") });
    api.addAccount({ login_id: "owner", role: "owner" });
    renderApp(api, "/team");
    const box = await screen.findByTestId("backups");
    await userEvent.click(await within(box).findByRole("button", { name: ko.backups.now }));
    expect(await within(box).findByRole("button", { name: ko.backups.running })).toBeDisabled();
    await waitFor(() => expect(within(box).getByText(/^backup-\d{8}-\d{4}\.tar\.gz$/)).toBeInTheDocument());
    expect(api.calls.filter((c) => c.method === "createBackup")).toHaveLength(1);
    expect(api.calls.filter((c) => c.method === "getJob").length).toBeGreaterThanOrEqual(2);
    expect(within(box).getByRole("button", { name: ko.backups.now })).toBeEnabled();
  });

  it("is not shown to a member, and the server refuses a member too", async () => {
    const api = makeFake({ session: session("member") });
    renderApp(api, "/team");
    expect(await screen.findByText(ko.team.forbidden)).toBeInTheDocument();
    expect(screen.queryByTestId("backups")).not.toBeInTheDocument();
    expect(api.calls.some((c) => c.method === "listBackups")).toBe(false);
    await expect(api.listBackups()).rejects.toMatchObject({ status: 403, code: "auth.forbidden" });
  });
});
