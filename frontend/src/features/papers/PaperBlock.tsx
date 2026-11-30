import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { BookOpen, ExternalLink, Info, Unlock, Lock, Upload } from "lucide-react";
import { Button } from "../../components/ui/button";
import { useApi } from "../../shared/api/context";
import { codeOf, errorKey } from "../../shared/api/errors";
import type { DocumentDetail } from "../../shared/api/types";

function Link({ href, children }: { href: string; children: string }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 break-all text-accent-text underline">
      {children}
      <ExternalLink className="size-3 shrink-0" aria-hidden />
    </a>
  );
}

/** 논문 자료(FR80~FR82)의 정보 묶음. 무료 공개본이 없으면 PDF를 직접 올리도록 안내한다. */
export function PaperBlock({ doc }: { doc: DocumentDetail }) {
  const { t } = useTranslation();
  const api = useApi();
  const navigate = useNavigate();
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const paper = doc.paper ?? null;
  const noOpenAccess = doc.status_detail === "paper.no_open_access";
  if (!paper && !noOpenAccess) return null;

  const upload = async (file: File | undefined) => {
    if (!file) return;
    setBusy(true);
    try {
      const { items } = await api.uploadFiles([file]);
      const r = items[0];
      if (r.result === "rejected") toast.error(t(errorKey(r.error_code)), { duration: Infinity, closeButton: true });
      else {
        toast.success(t("papers.uploaded"));
        if (r.document) navigate(`/documents/${r.document.id}`);
      }
    } catch (e) {
      toast.error(t(errorKey(codeOf(e))), { duration: Infinity, closeButton: true });
    } finally {
      setBusy(false);
    }
  };

  return (
    <section aria-label={t("papers.title")} data-testid="paper-block" className="rounded-[var(--radius-md)] border border-line-subtle bg-bg2 p-4">
      <h2 className="mb-2 flex items-center gap-2 text-base font-semibold leading-6 text-t1">
        <BookOpen className="size-4 text-accent-text" aria-hidden />
        {t("papers.title")}
      </h2>
      {paper && (
        <>
          <p className="break-anywhere text-sm font-medium text-t1">{paper.title}</p>
          <dl className="mt-2 grid grid-cols-[96px_minmax(0,1fr)] gap-x-3 gap-y-1 text-[13px]">
            {paper.authors.length > 0 && (
              <>
                <dt className="text-t3">{t("papers.authors")}</dt>
                <dd className="text-t2">{paper.authors.join(", ")}</dd>
              </>
            )}
            {paper.year !== null && (
              <>
                <dt className="text-t3">{t("papers.year")}</dt>
                <dd className="font-mono text-t2">{paper.year}</dd>
              </>
            )}
            {paper.venue && (
              <>
                <dt className="text-t3">{t("papers.venue")}</dt>
                <dd className="text-t2">{paper.venue}</dd>
              </>
            )}
            {paper.doi && (
              <>
                <dt className="text-t3">{t("papers.doi")}</dt>
                <dd className="font-mono text-xs">
                  <Link href={`https://doi.org/${paper.doi}`}>{paper.doi}</Link>
                </dd>
              </>
            )}
            {paper.landing_url && (
              <>
                <dt className="text-t3">{t("papers.landing")}</dt>
                <dd className="text-xs">
                  <Link href={paper.landing_url}>{paper.landing_url}</Link>
                </dd>
              </>
            )}
            {paper.pdf_url && (
              <>
                <dt className="text-t3">{t("papers.pdf")}</dt>
                <dd className="text-xs">
                  <Link href={paper.pdf_url}>{paper.pdf_url}</Link>
                </dd>
              </>
            )}
            <dt className="text-t3">{t("papers.access")}</dt>
            <dd>
              <span
                data-open-access={paper.open_access}
                className={`inline-flex h-5 items-center gap-1 rounded-[var(--radius-xs)] px-1.5 text-[11px] font-medium ${paper.open_access ? "bg-success-soft text-success" : "bg-warning-soft text-warning"}`}
              >
                {paper.open_access ? <Unlock className="size-3" aria-hidden /> : <Lock className="size-3" aria-hidden />}
                {paper.open_access ? t("papers.openAccess") : t("papers.closedAccess")}
              </span>
            </dd>
            {paper.license && (
              <>
                <dt className="text-t3">{t("papers.license")}</dt>
                <dd className="text-t2">{paper.license}</dd>
              </>
            )}
          </dl>
        </>
      )}
      {noOpenAccess && (
        <div role="status" data-testid="paper-no-oa" className="mt-3 flex gap-2 rounded-[var(--radius-sm)] bg-warning-soft p-3 text-[13px] text-warning">
          <Info className="mt-0.5 size-4 shrink-0" aria-hidden />
          <div className="space-y-2">
            <p>{t("papers.noOpenAccessNotice")}</p>
            <input ref={input} type="file" accept="application/pdf,.pdf" className="sr-only" aria-label={t("papers.uploadInput")} onChange={(e) => void upload(e.target.files?.[0])} />
            <Button variant="secondary" size="sm" loading={busy} onClick={() => input.current?.click()}>
              <Upload className="size-3.5" aria-hidden />
              {t("papers.uploadPdf")}
            </Button>
          </div>
        </div>
      )}
    </section>
  );
}
