import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { ApiProvider } from "../src/shared/api/context";
import { pollConfig } from "../src/shared/hooks";
import { useStatus } from "../src/shared/status";
import { useApi } from "../src/shared/api/context";
import { ApiError } from "../src/shared/api/client";
import { makeFake, renderApp } from "./helpers";

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
const statusCalls = (api: ReturnType<typeof makeFake>) => api.calls.filter((c) => c.method === "getStatus").length;

function Subscriber({ label, enabled = true }: { label: string; enabled?: boolean }) {
  const status = useStatus(useApi(), enabled);
  return <span data-testid={label}>{status.data ? `queue:${status.data.queue.ingest}` : status.error ? "error" : "loading"}</span>;
}

const original = pollConfig.statusMs;
beforeEach(() => {
  pollConfig.statusMs = 200;
});
afterEach(() => {
  pollConfig.statusMs = original;
  Object.defineProperty(document, "hidden", { configurable: true, value: false });
});

describe("one shared status poller", () => {
  it("sends one request per interval no matter how many components subscribe", async () => {
    const api = makeFake();
    render(
      <ApiProvider api={api}>
        {Array.from({ length: 6 }, (_, i) => (
          <Subscriber key={i} label={`s${i}`} />
        ))}
      </ApiProvider>,
    );
    await sleep(10);
    // 구독자가 여섯이어도 처음 요청은 한 번이다(예전에는 구독자마다 한 번씩 나갔다)
    expect(statusCalls(api)).toBe(1);
    await sleep(1000);
    const n = statusCalls(api);
    // 1.0초 동안 200ms 간격이면 5~6번 더. 구독자 수만큼 곱해지면 30번이 넘는다.
    expect(n).toBeGreaterThanOrEqual(4);
    expect(n).toBeLessThanOrEqual(8);
    for (let i = 0; i < 6; i++) expect(await screen.findByTestId(`s${i}`)).toHaveTextContent("queue:");
  });

  it("the whole shell plus extra subscribers still shares a single poll", async () => {
    const api = makeFake();
    renderApp(api);
    await sleep(900);
    const n = statusCalls(api);
    expect(n).toBeGreaterThanOrEqual(3);
    expect(n).toBeLessThanOrEqual(7);
  });

  it("pauses while the tab is hidden and asks again as soon as it is shown", async () => {
    const api = makeFake();
    render(
      <ApiProvider api={api}>
        <Subscriber label="a" />
        <Subscriber label="b" />
      </ApiProvider>,
    );
    await sleep(50);
    Object.defineProperty(document, "hidden", { configurable: true, value: true });
    const before = statusCalls(api);
    await sleep(700);
    expect(statusCalls(api)).toBe(before);
    Object.defineProperty(document, "hidden", { configurable: true, value: false });
    await act(async () => {
      document.dispatchEvent(new Event("visibilitychange"));
      await sleep(30);
    });
    expect(statusCalls(api)).toBe(before + 1);
  });

  it("stops asking once nothing is subscribed", async () => {
    const api = makeFake();
    const view = render(
      <ApiProvider api={api}>
        <Subscriber label="a" />
      </ApiProvider>,
    );
    await sleep(50);
    view.unmount();
    const before = statusCalls(api);
    await sleep(600);
    expect(statusCalls(api)).toBe(before);
  });

  // 로그인 방식에서 찾은 문제(2026-12-01): 로그인 화면에서도 상태를 계속 물어 401 이 쌓였고,
  // 로그인 직후 그 실패가 남아 몇 초 동안 "서버에 연결할 수 없습니다"가 떴다.
  it("does not ask while it is switched off, and asks at once when switched on", async () => {
    const api = makeFake();
    const tree = (enabled: boolean) => (
      <ApiProvider api={api}>
        <Subscriber label="a" enabled={enabled} />
      </ApiProvider>
    );
    const view = render(tree(false));
    await sleep(500);
    expect(statusCalls(api)).toBe(0);
    view.rerender(tree(true));
    await sleep(30);
    expect(statusCalls(api)).toBe(1);
    expect(await screen.findByTestId("a")).toHaveTextContent("queue:");
  });

  it("asks again at once when something subscribes after a failed answer", async () => {
    pollConfig.statusMs = 5000; // 간격이 길어도, 실패한 답을 들고 있으면 기다리지 않고 다시 묻는다
    const api = makeFake();
    api.failNext = { method: "getStatus", error: new ApiError(401, "auth.required") };
    const first = render(
      <ApiProvider api={api}>
        <Subscriber label="a" />
      </ApiProvider>,
    );
    expect(await screen.findByTestId("a")).toHaveTextContent("error");
    first.unmount();
    expect(statusCalls(api)).toBe(1);
    render(
      <ApiProvider api={api}>
        <Subscriber label="b" />
      </ApiProvider>,
    );
    await sleep(30);
    expect(statusCalls(api)).toBe(2);
    expect(await screen.findByTestId("b")).toHaveTextContent("queue:");
  });

  it("the shell does not ask for status while the login screen is shown", async () => {
    const api = makeFake({ session: { mode: "accounts", setup_required: false, user: null } });
    renderApp(api);
    expect(await screen.findByRole("button", { name: "로그인" })).toBeInTheDocument();
    await sleep(700);
    expect(statusCalls(api)).toBe(0);
  });
});
