import { useMemo, type ReactNode } from "react";
import { createBrowserRouter, createMemoryRouter, RouterProvider } from "react-router-dom";
import { TooltipProvider } from "../components/ui/tooltip";
import { ApiProvider } from "../shared/api/context";
import type { Api } from "../shared/api/types";
import { appRoutes } from "./routes";

export function AppProviders({ api, children }: { api: Api; children: ReactNode }) {
  return (
    <ApiProvider api={api}>
      <TooltipProvider>{children}</TooltipProvider>
    </ApiProvider>
  );
}

/** 실제 앱. `initialPath` 를 주면 메모리 길 안내(시험용)로 돈다. */
export function App({ api, initialPath }: { api: Api; initialPath?: string }) {
  const router = useMemo(
    () => (initialPath ? createMemoryRouter(appRoutes, { initialEntries: [initialPath] }) : createBrowserRouter(appRoutes)),
    [initialPath],
  );
  return (
    <AppProviders api={api}>
      <RouterProvider router={router} />
    </AppProviders>
  );
}
