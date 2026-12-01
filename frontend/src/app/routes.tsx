import type { RouteObject } from "react-router-dom";
import { AppShell } from "./AppShell";
import { HomePage } from "../pages/HomePage";
import { SearchPage } from "../pages/SearchPage";
import { DocumentPage } from "../pages/DocumentPage";
import { EditPage } from "../pages/EditPage";
import { PlaceholderPage } from "../pages/PlaceholderPage";
import { GalaxyRoute } from "../pages/GalaxyRoute";
import { CategoriesPage } from "../pages/CategoriesPage";
import { HistoryPage } from "../pages/HistoryPage";
import { TrashPage } from "../pages/TrashPage";
import { TeamPage } from "../pages/TeamPage";
import { ChangesPage } from "../pages/ChangesPage";
import { YggdrasilRoute } from "../pages/YggdrasilRoute";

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
      { path: "yggdrasil", element: <YggdrasilRoute /> },
      { path: "categories", element: <CategoriesPage /> },
      { path: "history", element: <HistoryPage /> },
      { path: "changes", element: <ChangesPage /> },
      { path: "trash", element: <TrashPage /> },
      { path: "team", element: <TeamPage /> },
      { path: "*", element: <PlaceholderPage /> },
    ],
  },
];
