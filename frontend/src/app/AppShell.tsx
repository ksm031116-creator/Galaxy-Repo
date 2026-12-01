import { useCallback, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { AlertTriangle, History, Home, LogOut, Orbit, Search, Settings, Trash2, Users, WifiOff, FolderTree, GitBranch, Undo2, type LucideIcon } from "lucide-react";
import { toast } from "sonner";
import { Toaster } from "../components/ui/misc";
import { Button } from "../components/ui/button";
import { Skeleton } from "../components/ui/misc";
import { Kbd } from "../components/ui/tooltip";
import { cn } from "../lib/utils";
import { useApi } from "../shared/api/context";
import { codeOf, errorKey } from "../shared/api/errors";
import { useStatus } from "../shared/status";
import { CommandPalette } from "./CommandPalette";
import { useShortcuts } from "./useShortcuts";
import { AuthGate } from "../features/auth/AuthGate";
import { SessionProvider, isOwner, useSession } from "./session";
import { UsageCompact } from "../features/usage/UsageCompact";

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
  { to: "/yggdrasil", key: "yggdrasil", icon: GitBranch },
  { to: "/categories", key: "categories", icon: FolderTree },
  { to: "/history", key: "history", icon: History },
  { to: "/changes", key: "changes", icon: Undo2 },
  { to: "/trash", key: "trash", icon: Trash2 },
];
const TEAM_NAV: NavItem = { to: "/team", key: "team", icon: Users };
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

/** 전체 틀. 세션(GET /api/session)을 한 번 읽어 모든 화면이 나눠 쓰게 한다. */
export function AppShell() {
  return (
    <SessionProvider>
      <Shell />
    </SessionProvider>
  );
}

function Shell() {
  const { t } = useTranslation();
  const api = useApi();
  const location = useLocation();
  const [paletteOpen, setPaletteOpen] = useState(false);
  const openPalette = useCallback(() => setPaletteOpen(true), []);
  useShortcuts(openPalette);

  const sessionState = useSession();
  const session = { data: sessionState.session };
  const accountsMode = session.data?.mode === "accounts";
  const needsAuth = !!session.data && accountsMode && (session.data.setup_required || !session.data.user);
  // 세션을 알기 전과 로그인 화면에서는 서버 상태를 묻지 않는다(로그인 전에는 401 이다)
  const status = useStatus(api, !!session.data && !needsAuth);

  const logout = async () => {
    try {
      await api.logout();
      await sessionState.reload();
    } catch (e) {
      toast.error(t(errorKey(codeOf(e))), { duration: Infinity, closeButton: true });
    }
  };

  const s = status.data;
  const processing = s?.documents.processing ?? 0;
  const serverDown = !!status.error && !s;
  const showTeam = accountsMode && isOwner(session.data);
  const bottomNav = showTeam ? [TEAM_NAV, ...BOTTOM_NAV] : BOTTOM_NAV;
  const current = [...MAIN_NAV, ...bottomNav].find((n) => (n.end ? location.pathname === n.to : location.pathname.startsWith(n.to)));

  // 로그인 전에는 사이드바 없이 계정 화면만 보인다. 주소는 그대로라 로그인하면 원래 가려던 화면이 열린다.
  if (needsAuth) return <AuthGate session={session.data!} reload={sessionState.reload} />;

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
            {bottomNav.map((n) => (
              <SideLink key={n.key} item={n} />
            ))}
          </div>
        </nav>
        {accountsMode && session.data?.user?.role === "member" && <UsageCompact />}
        {session.data?.user && (
          <div className="mt-3 flex items-center gap-1 px-2">
            <p className="min-w-0 flex-1 truncate font-mono text-xs text-t3">{t("session.user", { id: session.data.user.login_id })}</p>
            {accountsMode && (
              <Button variant="ghost" size="sm" onClick={() => void logout()}>
                <LogOut className="size-3.5" aria-hidden />
                {t("session.logout")}
              </Button>
            )}
          </div>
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
          {sessionState.loading && !session.data ? (
            <div className="space-y-3 p-6" aria-busy aria-label={t("session.checking")}>
              <Skeleton className="h-8 w-1/3" />
              <Skeleton className="h-40" />
            </div>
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
