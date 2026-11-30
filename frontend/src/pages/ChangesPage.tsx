import { useState } from "react";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Bot, Undo2 } from "lucide-react";
import { Button } from "../components/ui/button";
import { AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogTitle } from "../components/ui/dialog";
import { DocRowSkeleton } from "../components/doc-row";
import { formatDate, formatExact } from "../lib/format";
import { useApi } from "../shared/api/context";
import { codeOf, errorKey } from "../shared/api/errors";
import { useLoad } from "../shared/hooks";
import type { ChangeSet } from "../shared/api/types";

/** 서버는 `summary` 에 문장이 아니라 코드를 준다. 모르는 코드는 그대로 보여 준다. */
function summaryText(t: (k: string, o?: Record<string, unknown>) => string, code: string): string {
  return t(`changes.summary.${code.replaceAll(".", "_")}`, { defaultValue: code });
}

/** AI 변경 묶음(FR72): AI가 한 번에 한 일을 묶음째 되돌린다 */
export function ChangesPage() {
  const { t, i18n } = useTranslation();
  const api = useApi();
  const list = useLoad(() => api.listChangeSets({ limit: 50 }), [api]);
  const [target, setTarget] = useState<ChangeSet | null>(null);
  const [busy, setBusy] = useState(false);

  const revert = async () => {
    if (!target) return;
    setBusy(true);
    try {
      await api.revertChangeSet(target.id);
      toast.success(t("changes.reverted"));
    } catch (e) {
      // 이미 되돌린 묶음(409 change_set.already_reverted)도 같은 길로 문구가 나가고, 목록을 새로 읽어 상태를 맞춘다
      toast.error(t(errorKey(codeOf(e))), { duration: Infinity, closeButton: true });
    } finally {
      setBusy(false);
      setTarget(null);
      await list.reload();
    }
  };

  const items = list.data?.items ?? [];
  return (
    <div className="mx-auto max-w-[1100px] space-y-4 p-6">
      <header>
        <h1 className="text-2xl font-[650] leading-8 text-t1">{t("changes.title")}</h1>
        <p className="mt-1 text-sm text-t3">{t("changes.help")}</p>
        <Link to="/history" className="mt-1 inline-block text-[13px] text-accent-text underline">
          {t("changes.toHistory")}
        </Link>
      </header>

      {list.loading && !list.data ? (
        <DocRowSkeleton />
      ) : list.error && !list.data ? (
        <p role="alert" className="py-6 text-center text-sm text-danger">
          {t("common.loadFailed")}
        </p>
      ) : items.length === 0 ? (
        <div className="flex flex-col items-center gap-1 py-16 text-center">
          <Undo2 className="size-8 text-t3" aria-hidden />
          <p className="text-base font-semibold text-t1">{t("changes.empty")}</p>
          <p className="text-sm text-t3">{t("changes.emptyHelp")}</p>
        </div>
      ) : (
        <ul aria-label={t("changes.listLabel")} className="divide-y divide-line-subtle rounded-[var(--radius-md)] border border-line-subtle bg-bg2">
          {items.map((c) => (
            <li key={c.id} data-changeset={c.id} data-reverted={!!c.reverted_at} className="flex items-center gap-4 px-4 py-3 text-[13px]">
              <span className="inline-flex h-5 shrink-0 items-center gap-1 rounded-[var(--radius-xs)] bg-accent-soft px-1.5 text-[11px] font-medium text-accent-text">
                <Bot className="size-3" aria-hidden />
                {t(`changes.kind.${c.kind}`)}
              </span>
              <span className="min-w-0 flex-1">
                <span className="block truncate text-t1">{summaryText(t, c.summary)}</span>
                <span className="block text-xs text-t3">
                  {t("changes.items", { count: c.item_count })}
                  {c.actor.on_behalf_of && ` · ${t("audit.onBehalf", { id: c.actor.on_behalf_of })}`}
                </span>
              </span>
              <time dateTime={c.at} title={formatExact(c.at, i18n.language)} className="w-28 shrink-0 text-right font-mono text-xs text-t3">
                {formatDate(c.at, i18n.language)}
              </time>
              {c.reverted_at ? (
                <span className="w-28 shrink-0 text-right text-xs text-t3">{t("changes.alreadyReverted", { when: formatDate(c.reverted_at, i18n.language) })}</span>
              ) : (
                <Button size="sm" variant="secondary" onClick={() => setTarget(c)} aria-label={`${t("changes.revert")}: ${summaryText(t, c.summary)}`}>
                  <Undo2 className="size-3.5" aria-hidden />
                  {t("changes.revert")}
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}

      <AlertDialog open={target !== null} onOpenChange={(o) => !o && setTarget(null)}>
        <AlertDialogContent>
          <AlertDialogTitle>{t("changes.confirmTitle")}</AlertDialogTitle>
          <AlertDialogDescription>{t("changes.confirmBody", { count: target?.item_count ?? 0 })}</AlertDialogDescription>
          <div className="mt-6 flex justify-end gap-2">
            <AlertDialogCancel autoFocus>{t("common.cancel")}</AlertDialogCancel>
            <AlertDialogAction
              disabled={busy}
              onClick={(e) => {
                e.preventDefault();
                void revert();
              }}
            >
              {t("changes.revert")}
            </AlertDialogAction>
          </div>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
