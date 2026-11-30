import { createContext, useContext, type ReactNode } from "react";
import { useApi } from "../shared/api/context";
import { useLoad } from "../shared/hooks";
import type { SessionResponse } from "../shared/api/types";

interface SessionState {
  /** 아직 불러오지 못했으면 null */
  session: SessionResponse | null;
  loading: boolean;
  reload: () => Promise<void>;
}

const SessionContext = createContext<SessionState>({ session: null, loading: true, reload: async () => undefined });

/** `GET /api/session` 을 한 번만 불러 모든 화면이 함께 쓴다. 로그인·로그아웃 뒤에는 reload 로 새로 읽는다. */
export function SessionProvider({ children }: { children: ReactNode }) {
  const api = useApi();
  const s = useLoad(() => api.getSession(), [api]);
  return <SessionContext.Provider value={{ session: s.data, loading: s.loading, reload: s.reload }}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionState {
  return useContext(SessionContext);
}

/** 소유자인가. 한 명이 쓰는 모드의 사용자도 소유자다. */
export function isOwner(session: SessionResponse | null): boolean {
  return session?.user?.role === "owner";
}
