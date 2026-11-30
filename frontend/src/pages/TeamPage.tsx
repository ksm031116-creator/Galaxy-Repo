import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Check, Clock, Lock, ShieldAlert, XCircle, type LucideIcon } from "lucide-react";
import { Button } from "../components/ui/button";
import { DocRowSkeleton } from "../components/doc-row";
import { isOwner, useSession } from "../app/session";
import { formatDate, formatExact } from "../lib/format";
import { ApiError } from "../shared/api/client";
import { useApi } from "../shared/api/context";
import { codeOf, errorKey } from "../shared/api/errors";
import { useLoad } from "../shared/hooks";
import { OwnerUsage } from "../features/usage/OwnerUsage";
import { SettingsForm } from "../features/usage/SettingsForm";
import { BackupSection } from "../features/backups/BackupSection";
import type { AccountItem, AccountStatus } from "../shared/api/types";

const STATUS_STYLE: Record<AccountStatus, { icon: LucideIcon; cls: string }> = {
  pending: { icon: Clock, cls: "bg-warning-soft text-warning" },
  approved: { icon: Check, cls: "bg-success-soft text-success" },
  rejected: { icon: XCircle, cls: "bg-danger-soft text-danger" },
  suspended: { icon: Lock, cls: "bg-danger-soft text-danger" },
  setup_pending: { icon: Clock, cls: "bg-warning-soft text-warning" },
  deleted: { icon: XCircle, cls: "bg-bg3 text-t3" },
};

function AccountStatusBadge({ status }: { status: AccountStatus }) {
  const { t } = useTranslation();
  const s = STATUS_STYLE[status];
  const Icon = s.icon;
  return (
    <span data-status={status} className={`inline-flex h-5 items-center gap-1 rounded-[var(--radius-xs)] px-1.5 text-[11px] font-medium ${s.cls}`}>
      <Icon className="size-3" aria-hidden />
      {t(`team.status.${status}`)}
    </span>
  );
}

/** 팀 관리(SC13): 소유자만. 가입 요청을 승인·거절하고 계정 상태를 본다. */
export function TeamPage() {
  const { t, i18n } = useTranslation();
  const api = useApi();
  const { session } = useSession();
  const allowed = session?.mode === "accounts" && isOwner(session);
  const [busy, setBusy] = useState<number | null>(null);

  const list = useLoad(async () => {
    // 소유자가 아니면 서버에 묻기 전에 같은 오류로 처리한다
    if (!allowed) throw new ApiError(403, "auth.forbidden");
    return api.listAccounts();
  }, [api, allowed]);

  const decide = async (a: AccountItem, kind: "approve" | "reject") => {
    setBusy(a.id);
    try {
      await (kind === "approve" ? api.approveAccount(a.id) : api.rejectAccount(a.id));
      toast.success(t(kind === "approve" ? "team.approved" : "team.rejected", { id: a.login_id }));
      await list.reload();
    } catch (e) {
      toast.error(t(errorKey(codeOf(e))), { duration: Infinity, closeButton: true });
    } finally {
      setBusy(null);
    }
  };

  if (list.error && codeOf(list.error) === "auth.forbidden") {
    return (
      <div role="alert" className="flex flex-col items-center gap-2 p-16 text-center">
        <ShieldAlert className="size-8 text-t3" aria-hidden />
        <h1 className="text-base font-semibold text-t1">{t("team.forbidden")}</h1>
        <p className="text-sm text-t3">{t("team.forbiddenHelp")}</p>
      </div>
    );
  }

  const items = list.data?.items ?? [];
  const pending = items.filter((a) => a.status === "pending");
  const others = items.filter((a) => a.status !== "pending");

  return (
    <div className="mx-auto max-w-[1100px] space-y-6 p-6">
      <header>
        <h1 className="text-2xl font-[650] leading-8 text-t1">{t("team.title")}</h1>
        <p className="mt-1 text-sm text-t3">{t("team.help")}</p>
      </header>

      {list.loading && !list.data ? (
        <DocRowSkeleton />
      ) : list.error && !list.data ? (
        <p role="alert" className="py-6 text-center text-sm text-danger">
          {t(errorKey(codeOf(list.error)))}
        </p>
      ) : (
        <>
          <section aria-labelledby="team-pending">
            <h2 id="team-pending" className="mb-2 text-base font-semibold leading-6 text-t1">
              {t("team.pendingTitle")}
            </h2>
            {pending.length === 0 ? (
              <p className="py-4 text-sm text-t3">{t("team.pendingEmpty")}</p>
            ) : (
              <ul aria-label={t("team.pendingTitle")} className="space-y-0.5">
                {pending.map((a) => (
                  <li key={a.id} className="flex min-h-[var(--row-h)] items-center gap-3 rounded-[var(--radius-sm)] px-3 py-1.5 hover:bg-bg3">
                    <span className="min-w-0 flex-1 truncate font-mono text-[13px] text-t1">{a.login_id}</span>
                    <AccountStatusBadge status={a.status} />
                    <time dateTime={a.created_at} title={formatExact(a.created_at, i18n.language)} className="w-28 shrink-0 text-right font-mono text-xs text-t3">
                      {formatDate(a.created_at, i18n.language)}
                    </time>
                    <Button size="sm" variant="primary" disabled={busy === a.id} onClick={() => void decide(a, "approve")} aria-label={`${t("team.approve")}: ${a.login_id}`}>
                      {t("team.approve")}
                    </Button>
                    <Button size="sm" variant="danger" disabled={busy === a.id} onClick={() => void decide(a, "reject")} aria-label={`${t("team.reject")}: ${a.login_id}`}>
                      {t("team.reject")}
                    </Button>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section aria-labelledby="team-accounts">
            <h2 id="team-accounts" className="mb-2 text-base font-semibold leading-6 text-t1">
              {t("team.accountsTitle")}
            </h2>
            <table aria-labelledby="team-accounts" className="w-full text-left text-[13px]">
              <thead className="text-xs text-t3">
                <tr>
                  <th className="py-1 font-normal">{t("team.colId")}</th>
                  <th className="py-1 font-normal">{t("team.colRole")}</th>
                  <th className="py-1 font-normal">{t("team.colStatus")}</th>
                  <th className="py-1 font-normal">{t("team.colDate")}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line-subtle">
                {others.map((a) => (
                  <tr key={a.id}>
                    <td className="py-2 font-mono text-t1">{a.login_id}</td>
                    <td className="py-2 text-t2">{t(`team.role.${a.role}`)}</td>
                    <td className="py-2">
                      <AccountStatusBadge status={a.status} />
                    </td>
                    <td className="py-2 font-mono text-xs text-t3" title={formatExact(a.created_at, i18n.language)}>
                      {formatDate(a.created_at, i18n.language)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>

          <OwnerUsage />
          <SettingsForm />
          <BackupSection />
        </>
      )}
    </div>
  );
}
