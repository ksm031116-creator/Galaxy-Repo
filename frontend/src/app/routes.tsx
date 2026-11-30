import type { RouteObject } from "react-router-dom";
import { AppShell } from "./AppShell";
import { HomePage } from "../pages/HomePage";
import { SearchPage } from "../pages/SearchPage";
import { DocumentPage } from "../pages/DocumentPage";
import { EditPage } from "../pages/EditPage";
import { PlaceholderPage } from "../pages/PlaceholderPage";
import { GalaxyRoute } from "../pages/GalaxyRoute";

/** 화면 길 안내. `/galaxy`(전체 구조)는 `src/galaxy/`의 화면을 필요할 때 불러온다. */
export const appRoutes: RouteObject[] = [
  {
    element: <AppShell />,
    children: [
      { index: true, element: <HomePage /> },
      { path: "search", element: <SearchPage /> },
      { path: "documents/:id", element: <DocumentPage /> },
      { path: "documents/:id/edit", element: <EditPage /> },
      { path: "galaxy", element: <GalaxyRoute /> },
      { path: "*", element: <PlaceholderPage /> },
    ],
  },
];
