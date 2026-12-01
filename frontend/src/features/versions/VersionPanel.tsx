import { useState } from "react";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Bot, GitCompare, RotateCcw, User } from "lucide-react";
import { Button } from "../../components/ui/button";
import { AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogTitle } from "../../components/ui/dialog";
import { formatDate, formatExact } from "../../lib/format";
import { useApi } from "../../shared/api/context";
import { codeOf, errorKey } from "../../shared/api/errors";
import { useLoad } from "../../shared/hooks";
import type { DocumentDetail, Version } from "../../shared/api/types";
import { compareWithCurrent } from "./compare";

const FIELD_KEYS = ["title", "summary", "keywords", "category", "body_markdown"];

function fieldLabel(t: (k: string, o?: Record<string, unknown>) => string, f: string): string {
  if (f === "body") return t("versions.field.body_markdown");
  return FIELD_KEYS.includes(f) ? t(`versions.field.${f}`) : f;
}

function Compare({ doc, version }: { doc: DocumentDetail; version: number }) {
  const { t } = useTranslation();
  const api = useApi();
  const { data, error, loading } = useLoad(() => api.getVersion(doc.id, version), [api, doc.id, version, doc.row_version]);
  if (loading && !data) return <p className="py-2 text-sm text-t3">{t("common.loading")}</p>;
  if (error || !data) return <p role="alert" className="py-2 text-sm text-danger">{t(errorKey(codeOf(error)))}</p>;
  const rows = compareWithCurrent(data.snapshot, doc);
  return (
    <div data-testid="version-compare" className="mt-2 overflow-hidden rounded-[var(--radius-sm)] border border-line-subtle">
      <div className="grid grid-cols-[96px_minmax(0,1fr)_minmax(0,1fr)] bg-bg3 text-xs text-t3">
        <span className="px-3 py-1.5" />
        <span className="px-3 py-1.5">{t("versions.thatVersion", { n: version })}</span>
        <span className="px-3 py-1.5">{t("versions.current")}</span>
      </div>
      {rows.map((r) => (
        <div key={r.field} data-field={r.field} data-changed={r.changed} className={`grid grid-cols-[96px_minmax(0,1fr)_minmax(0,1fr)] border-t border-line-subtle text-[13px] ${r.changed ? "bg-warning-soft" : ""}`}>
          <span className="px-3 py-2 text-t3">
            {fieldLabel(t, r.field)}
            {r.changed && <span className="ml-1 rounded-[var(--radius-xs)] bg-warning-soft px-1 text-[11px] text-warning">{t("versions.changed")}</span>}
          </span>
          <span className="break-anywhere whitespace-pre-wrap px-3 py-2 text-t2">{r.before || <span className="text-t3">{t("versions.empty")}</span>}</span>
          <span className="break-anywhere whitespace-pre-wrap px-3 py-2 text-t2">{r.now || <span className="text-t3">{t("versions.empty")}</span>}</span>
        </div>
      ))}
    </div>
  );
}

/** 자료 보기의 "버전" 칸: 목록, 지금과 견주기, 이 버전으로 되돌리기(FR71) */
export function VersionPanel({ doc, onRestored }: { doc: DocumentDetail; onRestored: () => void | Promise<void> }) {
  const { t, i18n } = useTranslation();
  const api = useApi();
  const list = useLoad(() => api.listVersions(doc.id), [api, doc.id, doc.row_version]);
  const [comparing, setComparing] = useState<number | null>(null);
  const [restoring, setRestoring] = useState<Version | null>(null);
  const [busy, setBusy] = useState(false);

  const restore = async () => {
    if (!restoring) return;
    setBusy(true);
    try {
      const restored = await api.restoreVersion(doc.id, restoring.version_no);
      toast.success(t("versions.restored", { n: restoring.version_no }));
      for (const note of restored.restore_notes ?? []) toast.info(t(`versions.notes.${note.replaceAll(".", "_")}`, { defaultValue: note }), { duration: Infinity, closeButton: true });
      setRestoring(null);
      setComparing(null);
      await onRestored();
      await list.reload();
    } catch (e) {
      setRestoring(null);
      toast.error(t(errorKey(codeOf(e))), { duration: Infinity, closeButton: true });
    } finally {
      setBusy(false);
    }
  };

  if (list.loading && !list.data) return <p className="text-sm text-t3">{t("common.loading")}</p>;
  if (list.error && !list.data) return <p role="alert" className="text-sm text-danger">{t(errorKey(codeOf(list.error)))}</p>;
  const items = list.data?.items ?? [];
  if (items.length === 0) {
    return (
      <div className="space-y-2">
        <p className="text-sm text-t3">{t("versions.none")}</p>
        <p className="text-sm">
          <Link to={`/yggdrasil?doc=${doc.id}`} className="text-accent-text underline">
            {t("yggdrasil.branchLink")}
          </Link>
        </p>
      </div>
    );
  }
  // 버전 N 은 N 번째 변경 "전"의 모습이라 지금 모습은 목록에 없다. 가장 위(최근)는 "바로 전 모습"이다.
  const newest = items[0].version_no;

  return (
    <div>
      <p className="mb-2 text-sm text-t3">{t("versions.help")}</p>
      <p className="mb-2 text-sm">
        <Link to={`/yggdrasil?doc=${doc.id}`} className="text-accent-text underline">
          {t("yggdrasil.branchLink")}
        </Link>
      </p>
      <ol aria-label={t("versions.title")} className="divide-y divide-line-subtle rounded-[var(--radius-md)] border border-line-subtle bg-bg2">
        {items.map((v) => {
          const ai = v.changed_by.kind === "ai";
          const who = ai ? t("versions.byAi") : (v.changed_by.login_id ?? t("versions.bySystem"));
          return (
            <li key={v.version_no} data-version={v.version_no} className="px-4 py-2">
              <div className="flex flex-wrap items-center gap-3 text-[13px]">
                <span className="font-mono text-t1">v{v.version_no}</span>
                <span data-actor={v.changed_by.kind} className={`inline-flex h-5 items-center gap-1 rounded-[var(--radius-xs)] px-1.5 text-[11px] font-medium ${ai ? "bg-accent-soft text-accent-text" : "bg-bg3 text-t2"}`}>
                  {ai ? <Bot className="size-3" aria-hidden /> : <User className="size-3" aria-hidden />}
                  {who}
                </span>
                <time dateTime={v.at} title={formatExact(v.at, i18n.language)} className="font-mono text-xs text-t3">
                  {formatDate(v.at, i18n.language)}
                </time>
                <span className="min-w-0 flex-1 text-t2">{v.fields.map((f) => fieldLabel(t, f)).join(", ")}</span>
                {v.version_no === newest && <span className="text-xs text-success">{t("versions.latest")}</span>}
                <Button size="sm" variant="secondary" aria-pressed={comparing === v.version_no} onClick={() => setComparing(comparing === v.version_no ? null : v.version_no)} aria-label={t("versions.compareWith", { n: v.version_no })}>
                  <GitCompare className="size-3.5" aria-hidden />
                  {t("versions.compare")}
                </Button>
                <Button size="sm" variant="secondary" onClick={() => setRestoring(v)} aria-label={t("versions.restoreFrom", { n: v.version_no })}>
                  <RotateCcw className="size-3.5" aria-hidden />
                  {t("versions.restore")}
                </Button>
              </div>
              {comparing === v.version_no && <Compare doc={doc} version={v.version_no} />}
            </li>
          );
        })}
      </ol>

      <AlertDialog open={restoring !== null} onOpenChange={(o) => !o && setRestoring(null)}>
        <AlertDialogContent>
          <AlertDialogTitle>{t("versions.restoreTitle", { n: restoring?.version_no })}</AlertDialogTitle>
          <AlertDialogDescription>{t("versions.restoreBody")}</AlertDialogDescription>
          <div className="mt-6 flex justify-end gap-2">
            <AlertDialogCancel autoFocus>{t("common.cancel")}</AlertDialogCancel>
            <AlertDialogAction
              disabled={busy}
              onClick={(e) => {
                e.preventDefault();
                void restore();
              }}
            >
              {t("versions.restoreConfirm")}
            </AlertDialogAction>
          </div>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
