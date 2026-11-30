import { useCallback, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { AlertTriangle, History, Home, KeyRound, Orbit, Search, Settings, Trash2, WifiOff, FolderTree, type LucideIcon } from "lucide-react";
import { Toaster } from "../components/ui/misc";
import { Kbd } from "../components/ui/tooltip";
import { cn } from "../lib/utils";
import { useApi } from "../shared/api/context";
import { errorKey } from "../shared/api/errors";
import { usePolling, useLoad } from "../shared/hooks";
import { CommandPalette } from "./CommandPalette";
import { useShortcuts } from "./useShortcuts";
import { PlaceholderPage } from "../pages/PlaceholderPage";

interface NavItem {
  to: string;
  key: string;
  icon: LucideIcon;
  end?: boolean;
}

const MAIN_NAV: NavItem[] = [
  { to: "/", key: "home", icon: Home, end: true },
  { to: "/search", key: "search", icon: Search },
  { to: "/galaxy", key: "galaxy", icon: Orbit },
  { to: "/categories", key: "categories", icon: FolderTree },
  { to: "/history", key: "history", icon: History },
  { to: "/trash", key: "trash", icon: Trash2 },
];
const BOTTOM_NAV: NavItem[] = [{ to: "/settings", key: "settings", icon: Settings }];

function SideLink({ item }: { item: NavItem }) {
  const { t } = useTranslation();
  const Icon = item.icon;
  return (
    <NavLink
      to={item.to}
      end={item.end}
      className={({ isActive }) =>
        cn(
          "flex h-8 items-center gap-2 rounded-[var(--radius-sm)] px-2 text-[13px] font-medium",
          isActive ? "bg-accent-soft text-t1" : "text-t2 hover:bg-bg3 hover:text-t1",
        )
      }
    >
      <Icon className="size-4" aria-hidden />
      {t(`nav.${item.key}`)}
    </NavLink>
  );
}

/** 전체 틀: 사이드바, 위쪽 바, 상태 안내, 본문. 세션과 서버 상태를 여기서 한 번만 확인한다. */
export function AppShell() {
  const { t } = useTranslation();
  const api = useApi();
  const location = useLocation();
  const [paletteOpen, setPaletteOpen] = useState(false);
  const openPalette = useCallback(() => setPaletteOpen(true), []);
  useShortcuts(openPalette);

  const status = useLoad(() => api.getStatus(), [api]);
  usePolling(status.reload, true);
  const session = useLoad(() => api.getSession(), [api]);

  const s = status.data;
  const processing = s?.documents.processing ?? 0;
  const serverDown = !!status.error && !s;
  const needsAccount = session.data && session.data.mode === "accounts" && !session.data.user;
  const needsSetup = session.data?.setup_required;
  const current = [...MAIN_NAV, ...BOTTOM_NAV].find((n) => (n.end ? location.pathname === n.to : location.pathname.startsWith(n.to)));

  return (
    <div className="flex h-full min-w-[1024px] bg-bg0 text-t2">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:rounded focus:bg-bg4 focus:px-3 focus:py-1 focus:text-t1">
        {t("common.skipToContent")}
      </a>
      <aside className="flex w-[var(--sidebar-w)] shrink-0 flex-col border-r border-line-subtle bg-bg1 p-3">
        <div className="mb-4 flex h-8 items-center gap-2 px-2 text-sm font-semibold text-t1">
          <Orbit className="size-4 text-accent-text" aria-hidden />
          {t("app.title")}
        </div>
        <nav aria-label={t("nav.label")} className="flex flex-1 flex-col gap-0.5">
          {MAIN_NAV.map((n) => (
            <SideLink key={n.key} item={n} />
          ))}
          <div className="mt-auto flex flex-col gap-0.5">
            {BOTTOM_NAV.map((n) => (
              <SideLink key={n.key} item={n} />
            ))}
          </div>
        </nav>
        {session.data?.user && (
          <p className="mt-3 truncate px-2 font-mono text-xs text-t3">{t("session.user", { id: session.data.user.login_id })}</p>
        )}
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-[var(--topbar-h)] shrink-0 items-center gap-4 border-b border-line-subtle bg-bg1 px-4">
          <div className="w-40 truncate text-[13px] font-medium text-t1">{current ? t(`nav.${current.key}`) : t("app.title")}</div>
          <button
            type="button"
            onClick={openPalette}
            className="mx-auto flex h-8 w-full max-w-md items-center gap-2 rounded-[var(--radius-sm)] border border-line bg-bg3 px-3 text-[13px] text-t3 hover:border-line-strong"
          >
            <Search className="size-4" aria-hidden />
            <span className="flex-1 text-left">{t("topbar.palette")}</span>
            <Kbd>Ctrl K</Kbd>
          </button>
          <div className="flex w-40 justify-end">
            <span
              role="status"
              className={cn(
                "inline-flex h-6 items-center rounded-[var(--radius-xs)] px-2 text-xs font-medium",
                processing > 0 ? "bg-info-soft text-info" : "text-t3",
              )}
            >
              {processing > 0 ? t("topbar.processing", { count: processing }) : t("topbar.processingNone")}
            </span>
          </div>
        </header>

        {serverDown && (
          <div role="alert" className="flex items-center gap-2 border-b border-line-subtle bg-danger-soft px-4 py-2 text-[13px] text-danger">
            <WifiOff className="size-4 shrink-0" aria-hidden />
            {t("banner.serverDown")}
          </div>
        )}
        {s && !s.ai.available && (
          <div role="status" data-testid="ai-banner" className="flex items-center gap-2 border-b border-line-subtle bg-warning-soft px-4 py-2 text-[13px] text-warning">
            <AlertTriangle className="size-4 shrink-0" aria-hidden />
            <span>
              {t("banner.aiWaiting", { reason: t(errorKey(s.ai.reason ?? "ai.unavailable")) })}
              <span className="ml-2 text-t2">{t("banner.aiWaitingHelp")}</span>
            </span>
          </div>
        )}

        <main id="main" tabIndex={-1} className="min-h-0 flex-1 overflow-y-auto">
          {needsSetup || needsAccount ? (
            <PlaceholderPage
              icon={KeyRound}
              title={needsSetup ? t("session.setupRequired") : t("session.loginRequired")}
              help={needsSetup ? t("session.setupRequiredHelp") : t("session.loginRequiredHelp")}
            />
          ) : (
            <Outlet />
          )}
        </main>
      </div>

      <CommandPalette open={paletteOpen} onOpenChange={setPaletteOpen} />
      <Toaster />
    </div>
  );
}
