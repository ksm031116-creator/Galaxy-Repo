import { createContext, useContext, useMemo, type ReactNode } from "react";
import { ApiError } from "./client";
import { emitAuthRequired } from "./authEvents";
import type { Api } from "./types";
import { httpApi } from "./http";

const ApiContext = createContext<Api>(httpApi);

/** 어떤 요청이든 401 auth.required 로 끝나면 알림을 보내, 화면이 로그인 화면으로 바뀌게 한다. */
export function watchAuth(api: Api): Api {
  return new Proxy(api, {
    get(target, prop) {
      const value = Reflect.get(target, prop, target) as unknown;
      if (typeof value !== "function") return value;
      return (...args: unknown[]) => {
        const result = (value as (...a: unknown[]) => unknown).apply(target, args);
        if (result instanceof Promise) {
          return result.catch((e: unknown) => {
            if (e instanceof ApiError && e.status === 401 && (e.code === "auth.required" || e.code === null)) emitAuthRequired();
            throw e;
          });
        }
        return result;
      };
    },
  });
}

export function ApiProvider({ api, children }: { api: Api; children: ReactNode }) {
  // 진짜 창구(httpApi)는 apiFetch 가 직접 알린다
  const watched = useMemo(() => (api === httpApi ? api : watchAuth(api)), [api]);
  return <ApiContext.Provider value={watched}>{children}</ApiContext.Provider>;
}

export function useApi(): Api {
  return useContext(ApiContext);
}
