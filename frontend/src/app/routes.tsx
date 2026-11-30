import type { RouteObject } from "react-router-dom";
import { AppShell } from "./AppShell";
import { HomePage } from "../pages/HomePage";
import { SearchPage } from "../pages/SearchPage";
import { DocumentPage } from "../pages/DocumentPage";
import { EditPage } from "../pages/EditPage";
import { PlaceholderPage } from "../pages/PlaceholderPage";

/**
 * 화면 길 안내.
 * `/galaxy`(전체 구조)는 다른 작업(galaxy-view)이 만든다. 합칠 때 아래 catch-all 위에
 * `{ path: "galaxy", element: <GalaxyPage /> }` 한 줄을 더한다. 그전에는 "준비 중" 화면이 나온다.
 */
export const appRoutes: RouteObject[] = [
  {
    element: <AppShell />,
    children: [
      { index: true, element: <HomePage /> },
      { path: "search", element: <SearchPage /> },
      { path: "documents/:id", element: <DocumentPage /> },
      { path: "documents/:id/edit", element: <EditPage /> },
      { path: "*", element: <PlaceholderPage /> },
    ],
  },
];
