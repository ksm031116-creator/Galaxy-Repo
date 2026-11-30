import { useSyncExternalStore } from "react";
import { pollConfig } from "./hooks";
import type { Api, StatusResponse } from "./api/types";

export interface StatusSnapshot {
  data: StatusResponse | null;
  error: unknown;
}

/**
 * `GET /api/status` 를 묻는 단 하나의 창구. 화면 여러 곳이 `useStatus()` 로 구독해도 요청은 간격마다 한 번만 나간다.
 * 구독자가 없으면 멈추고, 탭이 숨겨져 있으면 묻지 않으며, 앞의 요청이 끝나기 전에는 새로 묻지 않는다.
 */
export class StatusPoller {
  private listeners = new Set<() => void>();
  private timer: ReturnType<typeof setInterval> | null = null;
  private inflight: Promise<void> | null = null;
  private lastAt = 0;
  private snap: StatusSnapshot = { data: null, error: null };

  constructor(private readonly api: Api) {}

  subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener);
    if (this.listeners.size === 1) this.start();
    return () => {
      this.listeners.delete(listener);
      if (this.listeners.size === 0) this.stop();
    };
  };

  getSnapshot = (): StatusSnapshot => this.snap;

  /** 지금 한 번 묻는다. 이미 묻는 중이면 그 요청을 같이 기다린다. */
  refresh(): Promise<void> {
    if (this.inflight) return this.inflight;
    this.inflight = this.api
      .getStatus()
      .then(
        (data) => {
          // 값이 그대로면 구독자를 깨우지 않는다(화면이 괜히 다시 그려지지 않게)
          if (this.snap.error !== null || JSON.stringify(data) !== JSON.stringify(this.snap.data)) this.snap = { data, error: null };
          else return false;
          return true;
        },
        (error: unknown) => {
          if (this.snap.error !== null && codeOfError(this.snap.error) === codeOfError(error)) return false;
          this.snap = { data: this.snap.data, error };
          return true;
        },
      )
      .then((changed) => {
        this.inflight = null;
        this.lastAt = Date.now();
        if (changed) for (const l of [...this.listeners]) l();
      });
    return this.inflight;
  }

  private start(): void {
    const ms = pollConfig.statusMs;
    if (Date.now() - this.lastAt >= ms / 2) void this.refresh(); // 방금 받은 값이 있으면 바로 다시 묻지 않는다
    this.timer = setInterval(() => {
      if (!document.hidden) void this.refresh();
    }, ms);
    document.addEventListener("visibilitychange", this.onVisible);
  }

  private stop(): void {
    if (this.timer) clearInterval(this.timer);
    this.timer = null;
    document.removeEventListener("visibilitychange", this.onVisible);
  }

  private onVisible = (): void => {
    if (!document.hidden) void this.refresh();
  };
}

function codeOfError(e: unknown): string {
  return e instanceof Error ? e.message : String(e);
}

const pollers = new WeakMap<Api, StatusPoller>();

export function statusPollerFor(api: Api): StatusPoller {
  let p = pollers.get(api);
  if (!p) {
    p = new StatusPoller(api);
    pollers.set(api, p);
  }
  return p;
}

/** 위쪽 안내와 다른 화면이 함께 쓰는 서버 상태. 몇 군데서 불러도 요청은 하나다. */
export function useStatus(api: Api): StatusSnapshot & { reload: () => Promise<void> } {
  const poller = statusPollerFor(api);
  const snap = useSyncExternalStore(poller.subscribe, poller.getSnapshot);
  return { ...snap, reload: () => poller.refresh() };
}
