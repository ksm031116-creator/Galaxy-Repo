import { useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { RotateCcw, Trash2 } from "lucide-react";
import { Button } from "../components/ui/button";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogTitle,
} from "../components/ui/dialog";
import { CategoryBadge } from "../components/badges";
import { DocRowSkeleton } from "../components/doc-row";
import { isOwner, useSession } from "../app/session";
import { restoreWithToast } from "../features/trash/restore";
import { daysUntil, formatExact } from "../lib/format";
import { useApi } from "../shared/api/context";
import { codeOf, errorKey } from "../shared/api/errors";
import { useLoad } from "../shared/hooks";
import type { TrashItem } from "../shared/api/types";

/** 휴지통(SC10): 남은 날수, 복원, 소유자 전용 완전 삭제 */
export function TrashPage() {
  const { t, i18n } = useTranslation();
  const api = useApi();
  const { session } = useSession();
  const owner = isOwner(session);
  const list = useLoad(() => api.listTrash(), [api]);
  const [busy, setBusy] = useState<number | null>(null);
  const [purgeTarget, setPurgeTarget] = useState<TrashItem | null>(null);

  const restore = async (item: TrashItem) => {
    setBusy(item.id);
    const ok = await restoreWithToast(api, t, item.id, item.title);
    setBusy(null);
    if (ok) await list.reload();
  };

  const purge = async () => {
    const item = purgeTarget;
    if (!item) return;
    setBusy(item.id);
    try {
      await api.purgeTrash(item.id);
      toast.success(t("trash.purged"));
      setPurgeTarget(null);
      await list.reload();
    } catch (e) {
      setPurgeTarget(null);
      toast.error(t(errorKey(codeOf(e))), { duration: Infinity, closeButton: true });
    } finally {
      setBusy(null);
    }
  };

  const items = list.data?.items ?? [];

  return (
    <div className="mx-auto max-w-[1100px] space-y-4 p-6">
      <header>
        <h1 className="text-2xl font-[650] leading-8 text-t1">{t("trash.title")}</h1>
        <p className="mt-1 text-sm text-t3">{t("trash.help")}</p>
      </header>

      {list.loading && !list.data ? (
        <DocRowSkeleton />
      ) : list.error && !list.data ? (
        <p role="alert" className="py-6 text-center text-sm text-danger">
          {t("common.loadFailed")}
        </p>
      ) : items.length === 0 ? (
        <div className="flex flex-col items-center gap-1 py-16 text-center">
          <Trash2 className="size-8 text-t3" aria-hidden />
          <p className="text-base font-semibold text-t1">{t("trash.emptyTitle")}</p>
          <p className="text-sm text-t3">{t("trash.emptyHelp")}</p>
        </div>
      ) : (
        <ul aria-label={t("trash.listLabel")} className="space-y-0.5">
          {items.map((item) => {
            const days = daysUntil(item.purge_at);
            return (
              <li key={item.id} className="flex min-h-[var(--row-h)] items-center gap-3 rounded-[var(--radius-sm)] px-3 py-1.5 hover:bg-bg3 focus-within:bg-bg3">
                <span className="min-w-0 flex-1 truncate text-sm font-medium leading-5 text-t1">{item.title}</span>
                <CategoryBadge category={item.category} />
                <span title={formatExact(item.purge_at, i18n.language)} className="w-40 shrink-0 text-right text-xs text-t3">
                  {days > 0 ? t("trash.daysLeft", { count: days }) : t("trash.lastDay")}
                </span>
                <Button size="sm" variant="secondary" loading={busy === item.id} onClick={() => void restore(item)} aria-label={`${t("trash.restore")}: ${item.title}`}>
                  <RotateCcw className="size-3.5" aria-hidden />
                  {t("trash.restore")}
                </Button>
                {owner && (
                  <Button size="sm" variant="danger" disabled={busy === item.id} onClick={() => setPurgeTarget(item)} aria-label={`${t("trash.purge")}: ${item.title}`}>
                    <Trash2 className="size-3.5" aria-hidden />
                    {t("trash.purge")}
                  </Button>
                )}
              </li>
            );
          })}
        </ul>
      )}

      <AlertDialog open={purgeTarget !== null} onOpenChange={(o) => !o && setPurgeTarget(null)}>
        <AlertDialogContent>
          <AlertDialogTitle>{t("trash.purgeTitle")}</AlertDialogTitle>
          <AlertDialogDescription>{t("trash.purgeBody", { title: purgeTarget?.title ?? "" })}</AlertDialogDescription>
          <div className="mt-6 flex justify-end gap-2">
            <AlertDialogCancel autoFocus>{t("common.cancel")}</AlertDialogCancel>
            <AlertDialogAction
              onClick={(e) => {
                e.preventDefault();
                void purge();
              }}
            >
              {t("trash.purgeConfirm")}
            </AlertDialogAction>
          </div>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
