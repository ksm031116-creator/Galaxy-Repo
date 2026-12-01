import { useEffect, useState, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { AlertTriangle, Download, FileQuestion, Lock, Pencil, RefreshCw, RotateCw, Sparkles, Trash2 } from "lucide-react";
import { Button } from "../components/ui/button";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogTitle,
} from "../components/ui/dialog";
import { Skeleton } from "../components/ui/misc";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../components/ui/tabs";
import { CategoryPath, StatusBadge } from "../components/badges";
import { Markdown } from "../components/markdown";
import { CodeBody, parseFencedCode } from "../components/code-body";
import { NewRevision } from "../features/versions/NewRevision";
import { formatBytes, formatDate } from "../lib/format";
import { ApiError } from "../shared/api/client";
import { useApi } from "../shared/api/context";
import { codeOf, errorKey } from "../shared/api/errors";
import { isUnfinished, useLoad, usePolling } from "../shared/hooks";
import { notifyDeleted } from "../features/trash/restore";
import { PaperBlock } from "../features/papers/PaperBlock";
import { VersionPanel } from "../features/versions/VersionPanel";
import { RelatedBlock } from "../features/related/RelatedBlock";

export function ManualBadge({ label }: { label: string }) {
  const { t } = useTranslation();
  return (
    <span title={label} className="inline-flex h-5 items-center gap-1 rounded-[var(--radius-xs)] bg-accent-soft px-1.5 text-[11px] font-medium text-accent-text">
      <Lock className="size-3" aria-hidden />
      {t("doc.manual")}
      <span className="sr-only"> ({label})</span>
    </span>
  );
}

function InfoRow({ label, children, mono }: { label: string; children: ReactNode; mono?: boolean }) {
  return (
    <div className="py-2">
      <dt className="text-xs leading-4 text-t3">{label}</dt>
      <dd className={mono ? "break-anywhere mt-0.5 font-mono text-xs text-t2" : "mt-0.5 text-[13px] text-t2"}>{children}</dd>
    </div>
  );
}

/** 자료 보기(SC05) */
export function DocumentPage() {
  const { t, i18n } = useTranslation();
  const api = useApi();
  const navigate = useNavigate();
  const id = Number(useParams().id);
  const { data: doc, error, loading, reload } = useLoad(() => api.getDocument(id), [api, id]);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [busy, setBusy] = useState<"reanalyze" | "retry" | "delete" | null>(null);

  usePolling(reload, !!doc && isUnfinished(doc.status));

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement | null;
      if (e.ctrlKey || e.metaKey || e.altKey || e.isComposing || (el && (el.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName)))) return;
      if (document.querySelector("[role=dialog],[role=alertdialog]")) return;
      if (e.key.toLowerCase() === "e") navigate(`/documents/${id}/edit`);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [id, navigate]);

  if (loading && !doc) {
    return (
      <div className="mx-auto max-w-[1100px] space-y-3 p-6" aria-busy>
        <Skeleton className="h-8 w-1/2" />
        <Skeleton className="h-24" />
        <Skeleton className="h-64" />
      </div>
    );
  }
  if (error || !doc) {
    const notFound = error instanceof ApiError && (error.status === 404 || error.code === "document.not_found");
    return (
      <div className="flex flex-col items-center gap-2 p-16 text-center" role="alert">
        <FileQuestion className="size-8 text-t3" aria-hidden />
        <h1 className="text-base font-semibold text-t1">{notFound ? t("doc.notFound") : t("common.loadFailed")}</h1>
        <p className="text-sm text-t3">{notFound ? t("doc.notFoundHelp") : t(errorKey(codeOf(error)))}</p>
        <Button asChild variant="primary" className="mt-2">
          <Link to="/">{t("nav.goHome")}</Link>
        </Button>
      </div>
    );
  }

  const reason = doc.status_detail ? t(errorKey(doc.status_detail)) : null;
  const failed = doc.status === "convert_failed" || doc.status === "ai_failed";

  const run = async (kind: "reanalyze" | "retry") => {
    setBusy(kind);
    try {
      await (kind === "reanalyze" ? api.reanalyze(doc.id) : api.retry(doc.id));
      toast.success(t(kind === "reanalyze" ? "doc.reanalyzing" : "doc.retrying"));
      await reload();
    } catch (e) {
      toast.error(t(errorKey(codeOf(e))), { duration: Infinity, closeButton: true });
    } finally {
      setBusy(null);
    }
  };

  const remove = async () => {
    setBusy("delete");
    try {
      await api.deleteDocument(doc.id);
      setConfirmDelete(false);
      notifyDeleted(api, t, doc);
      navigate("/");
    } catch (e) {
      setBusy(null);
      setConfirmDelete(false);
      toast.error(t(errorKey(codeOf(e))), { duration: Infinity, closeButton: true });
    }
  };

  return (
    <div className="mx-auto max-w-[1100px] p-6">
      <header className="mb-6 space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="break-anywhere text-2xl font-[650] leading-8 text-t1">{doc.title}</h1>
          {doc.locks.title && <ManualBadge label={t("doc.manualTitle")} />}
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <CategoryPath category={doc.category} />
          {doc.locks.category && <ManualBadge label={t("doc.manualCategory")} />}
          <StatusBadge status={doc.status} />
        </div>
        <div className="flex flex-wrap gap-2 pt-1">
          <Button asChild variant="secondary">
            <Link to={`/documents/${doc.id}/edit`}>
              <Pencil className="size-3.5" aria-hidden />
              {t("doc.edit")}
            </Link>
          </Button>
          {doc.has_original && (
            <Button asChild variant="secondary">
              <a href={api.originalUrl(doc.id)} download>
                <Download className="size-3.5" aria-hidden />
                {t("doc.download")}
              </a>
            </Button>
          )}
          <NewRevision documentId={doc.id} onUploaded={reload} />
          <Button variant="secondary" loading={busy === "reanalyze"} onClick={() => void run("reanalyze")}>
            <Sparkles className="size-3.5" aria-hidden />
            {t("doc.reanalyze")}
          </Button>
          {doc.status === "convert_failed" && (
            <Button variant="secondary" loading={busy === "retry"} onClick={() => void run("retry")}>
              <RotateCw className="size-3.5" aria-hidden />
              {t("doc.retryConvert")}
            </Button>
          )}
          <Button variant="danger" onClick={() => setConfirmDelete(true)}>
            <Trash2 className="size-3.5" aria-hidden />
            {t("doc.delete")}
          </Button>
        </div>
      </header>

      {(failed || doc.status === "waiting_ai" || isUnfinished(doc.status)) && (
        <p
          role={failed ? "alert" : "status"}
          data-testid="status-note"
          className={`mb-4 flex items-center gap-2 rounded-[var(--radius-sm)] px-3 py-2 text-[13px] ${failed ? "bg-danger-soft text-danger" : doc.status === "waiting_ai" ? "bg-warning-soft text-warning" : "bg-info-soft text-info"}`}
        >
          {failed ? <AlertTriangle className="size-4 shrink-0" aria-hidden /> : <RefreshCw className="size-4 shrink-0" aria-hidden />}
          <span>
            {failed ? t("doc.failedNote") : doc.status === "waiting_ai" ? t("doc.waitingNote") : t("doc.processingNote")}
            {reason && `: ${reason}`}
            {doc.status === "waiting_ai" && (doc.status_detail === "ai.quota" || doc.status_detail === "ai.member_disabled") && (
              <span data-testid="waiting-help" className="mt-0.5 block text-t2">
                {t(doc.status_detail === "ai.quota" ? "doc.waitingQuotaHelp" : "doc.waitingDisabledHelp")}
              </span>
            )}
          </span>
        </p>
      )}

      <div className="grid grid-cols-[minmax(0,1fr)_320px] gap-8">
        <div className="min-w-0 space-y-6">
          <PaperBlock doc={doc} />

          <details open className="rounded-[var(--radius-md)] border border-line-subtle bg-bg2 p-4">
            <summary className="flex cursor-pointer items-center gap-2 text-base font-semibold leading-6 text-t1">
              {t("doc.summary")}
              {doc.locks.summary && <ManualBadge label={t("doc.manualSummary")} />}
            </summary>
            <p className="mt-2 text-sm text-t2">{doc.summary ?? <span className="text-t3">{t("doc.summaryEmpty")}</span>}</p>
            {doc.partial_summary && <p className="mt-1 text-xs text-warning">{t("doc.summaryPartial")}</p>}
            {doc.keywords.length > 0 && (
              <ul aria-label={t("doc.keywords")} className="mt-3 flex flex-wrap gap-1.5">
                {doc.keywords.map((k) => (
                  <li key={k} className="rounded-[var(--radius-xs)] bg-bg3 px-1.5 text-[11px] leading-5 text-t2">
                    {k}
                  </li>
                ))}
              </ul>
            )}
          </details>

          <Tabs defaultValue="text">
            <TabsList>
              <TabsTrigger value="text">{t("doc.tabText")}</TabsTrigger>
              <TabsTrigger value="original">{t("doc.tabOriginal")}</TabsTrigger>
              <TabsTrigger value="versions">{t("versions.tab")}</TabsTrigger>
            </TabsList>
            <TabsContent value="text" className="pt-4">
              {(() => {
                const code = parseFencedCode(doc.body_markdown);
                if (code) return <CodeBody lang={code.lang} code={code.code} />;
                return doc.body_markdown.trim() ? <Markdown>{doc.body_markdown}</Markdown> : <p className="text-sm text-t3">{t("doc.bodyEmpty")}</p>;
              })()}
            </TabsContent>
            <TabsContent value="versions" className="pt-4">
              <VersionPanel doc={doc} onRestored={reload} />
            </TabsContent>
            <TabsContent value="original" className="pt-4">
              {doc.has_original ? (
                <div className="space-y-2">
                  <p className="text-sm text-t3">{t("doc.originalHelp")}</p>
                  <Button asChild variant="secondary">
                    <a href={api.originalUrl(doc.id)} download>
                      <Download className="size-3.5" aria-hidden />
                      {t("doc.download")}
                    </a>
                  </Button>
                </div>
              ) : (
                <p className="text-sm text-t3">{t("doc.noOriginal")}</p>
              )}
            </TabsContent>
          </Tabs>

          <RelatedBlock id={doc.id} />
        </div>

        <aside aria-label={t("doc.info")} className="divide-y divide-line-subtle border-l border-line-subtle pl-6">
          <dl>
            <InfoRow label={t("doc.kind")}>{t(`kind.${doc.kind}`)}</InfoRow>
            {doc.original_name && <InfoRow label={t("doc.originalName")} mono>{doc.original_name}</InfoRow>}
            {doc.size_bytes !== null && <InfoRow label={t("doc.size")} mono>{formatBytes(doc.size_bytes)}</InfoRow>}
            {doc.source_url && (
              <InfoRow label={t("doc.sourceUrl")} mono>
                <a href={doc.source_url} target="_blank" rel="noopener noreferrer" className="text-accent-text underline">
                  {doc.source_url}
                </a>
              </InfoRow>
            )}
            <InfoRow label={t("doc.added")} mono>{formatDate(doc.created_at, i18n.language)}</InfoRow>
            <InfoRow label={t("doc.updated")} mono>{formatDate(doc.updated_at, i18n.language)}</InfoRow>
            {doc.converter && <InfoRow label={t("doc.converter")} mono>{doc.converter}</InfoRow>}
          </dl>
          <dl>
            <InfoRow label={t("doc.reason")}>{doc.category_reason ?? <span className="text-t3">{t("doc.reasonEmpty")}</span>}</InfoRow>
            {doc.category_root && <InfoRow label={t("doc.categoryRoot")}>{doc.category_root.path.map((p) => p.name).join(" › ")}</InfoRow>}
            {doc.quality_note && <InfoRow label={t("doc.info")}>{t("doc.qualityNote", { note: t(`errors.${doc.quality_note}`, { defaultValue: doc.quality_note }) })}</InfoRow>}
          </dl>
        </aside>
      </div>

      <AlertDialog open={confirmDelete} onOpenChange={setConfirmDelete}>
        <AlertDialogContent>
          <AlertDialogTitle>{t("doc.deleteTitle")}</AlertDialogTitle>
          <AlertDialogDescription>{t("doc.deleteBody", { title: doc.title })}</AlertDialogDescription>
          <div className="mt-6 flex justify-end gap-2">
            <AlertDialogCancel autoFocus>{t("common.cancel")}</AlertDialogCancel>
            <AlertDialogAction
              onClick={(e) => {
                e.preventDefault();
                void remove();
              }}
              disabled={busy === "delete"}
            >
              {t("doc.deleteConfirm")}
            </AlertDialogAction>
          </div>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
