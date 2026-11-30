import { createContext, useContext, type ReactNode } from "react";
import type { Api } from "./types";
import { httpApi } from "./http";

const ApiContext = createContext<Api>(httpApi);

export function ApiProvider({ api, children }: { api: Api; children: ReactNode }) {
  return <ApiContext.Provider value={api}>{children}</ApiContext.Provider>;
}

export function useApi(): Api {
  return useContext(ApiContext);
}
