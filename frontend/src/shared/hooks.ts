import { useCallback, useEffect, useRef, useState } from "react";

/** 다시 물어보는 간격(ms). 시험에서는 줄여서 쓴다. statusMs 는 위쪽 안내(GET /api/status)용이다. */
export const pollConfig = { intervalMs: 2000, statusMs: 4000 };

/**
 * active 가 true 인 동안 ms 마다 fn 을 부른다. fn 이 바뀌어도 간격은 다시 시작하지 않는다.
 * 탭이 숨겨져 있으면 쉬고 다시 보이면 바로 한 번 부른다. 앞의 호출이 끝나지 않았으면 그 간격은 건너뛴다(요청이 쌓이지 않게).
 */
export function usePolling(fn: () => void | Promise<void>, active: boolean, ms: number = pollConfig.intervalMs) {
  const ref = useRef(fn);
  ref.current = fn;
  useEffect(() => {
    if (!active) return;
    let busy = false;
    const tick = async () => {
      if (busy || document.hidden) return;
      busy = true;
      try {
        await ref.current();
      } finally {
        busy = false;
      }
    };
    const id = setInterval(() => void tick(), ms);
    const onVisible = () => void tick();
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      clearInterval(id);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [active, ms]);
}

export interface Loaded<T> {
  data: T | null;
  error: unknown;
  loading: boolean;
  reload: () => Promise<void>;
  setData: (value: T | null) => void;
}

/** 불러오기 하나를 맡는다. `reload()` 는 깜빡임 없이(스켈레톤 없이) 조용히 다시 불러온다. */
export function useLoad<T>(loader: () => Promise<T>, deps: unknown[]): Loaded<T> {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  const alive = useRef(true);
  const loaderRef = useRef(loader);
  loaderRef.current = loader;
  const seq = useRef(0);

  const run = useCallback(async () => {
    const mine = ++seq.current;
    try {
      const value = await loaderRef.current();
      if (alive.current && mine === seq.current) {
        setData(value);
        setError(null);
      }
    } catch (e) {
      if (alive.current && mine === seq.current) setError(e);
    } finally {
      if (alive.current && mine === seq.current) setLoading(false);
    }
  }, []);

  useEffect(() => {
    alive.current = true;
    setLoading(true);
    setError(null); // 대상이 바뀌면 이전 대상의 오류를 남기지 않는다(조용한 reload 는 오류를 결과가 올 때까지 둔다)
    void run();
    return () => {
      alive.current = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  return { data, error, loading, reload: run, setData };
}

export const PROCESSING = ["queued", "converting", "indexing", "analyzing"] as const;
/** 화면이 계속 확인해야 하는 상태(끝나지 않은 것). AI 기다림도 포함한다. */
export function isUnfinished(status: string): boolean {
  return (PROCESSING as readonly string[]).includes(status) || status === "waiting_ai";
}
