import { useState } from "react";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Columns2, Download, ExternalLink, Rows2, RotateCcw } from "lucide-react";
import { Button } from "../../components/ui/button";
import { AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogTitle } from "../../components/ui/dialog";
import { cn } from "../../lib/utils";
import { formatBytes, formatExact } from "../../lib/format";
import { useApi } from "../../shared/api/context";
import { codeOf, errorKey } from "../../shared/api/errors";
import { useLoad } from "../../shared/hooks";
import type { DiffLine, YggDiff, YggOriginalValue } from "../../shared/api/types";
import { commitSentence, fieldLabel } from "../core/commitText";
import { splitRows, unifiedRows } from "../core/diffRows";
import { NodeMark } from "./Legend";

export type DiffMode = "unified" | "split";
const MODE_KEY = "ygg.diffMode";

export function readMode(): DiffMode {
  try {
    return localStorage.getItem(MODE_KEY) === "split" ? "split" : "unified";
  } catch {
    return "unified";
  }
}
function saveMode(m: DiffMode) {
  try {
    localStorage.setItem(MODE_KEY, m);
  } catch {
    /* 저장하지 못해도 화면은 그대로 쓴다 */
  }
}

const MARK: Record<DiffLine["op"], string> = { " ": " ", "-": "−", "+": "+" };
const OP_CLASS: Record<DiffLine["op"], string> = { " ": "ctx", "-": "del", "+": "add" };

/** 항목별 값 모양(API_CONTRACT)에 맞춰 문장으로 바꾼다. 모르는 항목·모양이 와도 죽지 않는다. */
function formatValue(t: (k: string) => string, field: string, v: unknown): string {
  const none = t("yggdrasil.diff.empty");
  if (field === "category" && Array.isArray(v)) return v.length ? v.join(" › ") : t("yggdrasil.diff.unclassified");
  if (field === "original" && v && typeof v === "object" && "name" in v) {
    const o = v as Partial<YggOriginalValue>;
    return [o.name, typeof o.size_bytes === "number" ? formatBytes(o.size_bytes) : "", String(o.hash ?? "").slice(0, 12)].filter(Boolean).join(" · ");
  }
  if (v === null || v === undefined || v === "") return none;
  if (Array.isArray(v)) return v.length ? v.join(", ") : none;
  if (typeof v === "object") return none;
  return String(v);
}

function Cell({ line, side }: { line: DiffLine | null; side: "old" | "new" }) {
  if (!line) return <div className="ygg-cell empty" aria-hidden />;
  const no = side === "old" ? line.old_no : line.new_no;
  return (
    <div className={cn("ygg-cell", OP_CLASS[line.op])} data-op={line.op}>
      <span className="ygg-no">{no ?? ""}</span>
      <span className="ygg-op">{MARK[line.op]}</span>
      <span className="ygg-text">{line.text || " "}</span>
    </div>
  );
}

/** 차이 본문(그림만). 데이터를 받아 그리기만 하므로 시험에서 직접 쓴다. */
export function DiffView({ diff, mode, monospace }: { diff: YggDiff; mode: DiffMode; monospace?: boolean }) {
  const { t } = useTranslation();
  const body = diff.body;
  const oldTotal = body.truncated ? undefined : body.old_total_lines;
  const mono = monospace ?? diff.to.document_language != null;
  return (
    <div data-testid="ygg-diff-view">
      {diff.fields.length > 0 && (
        <ul aria-label={t("yggdrasil.diff.fieldsTitle")} className="mb-3 space-y-1.5">
          {diff.fields.map((f) => (
            <li key={f.field} data-field={f.field} className="rounded-[var(--radius-sm)] border border-line-subtle bg-bg2 px-3 py-1.5 text-[13px]">
              <span className="text-xs text-t3">{fieldLabel(t, f.field)}</span>
              <div className="flex flex-wrap items-baseline gap-2">
                <span className="break-anywhere text-danger line-through decoration-1">{formatValue(t, f.field, f.before)}</span>
                <span aria-hidden className="text-t3">{"→"}</span>
                <span className="sr-only">{t("yggdrasil.diff.becomes")}</span>
                <span className="break-anywhere text-success">{formatValue(t, f.field, f.after)}</span>
              </div>
            </li>
          ))}
        </ul>
      )}

      {diff.from === null && <p className="mb-2 rounded-[var(--radius-sm)] bg-info-soft px-3 py-1.5 text-xs text-info">{t("yggdrasil.diff.first")}</p>}
      {!body.comparable ? (
        <p role="note" data-testid="ygg-not-comparable" className="rounded-[var(--radius-sm)] bg-warning-soft px-3 py-2 text-[13px] text-warning">
          {t("yggdrasil.diff.notComparable")}
        </p>
      ) : (
        <>
          <p className="mb-1.5 text-xs text-t3">
            {t("yggdrasil.diff.summary")}: <span className="font-mono text-success">+{body.added}</span> <span className="font-mono text-danger">{"−"}{body.removed}</span>
          </p>
          {body.hunks.length === 0 && <p className="text-sm text-t3">{t("yggdrasil.diff.noBodyChange")}</p>}
          {body.hunks.length > 0 && (
            <div className={cn("ygg-diff", mode, mono && "mono")} role="table" aria-label={t("yggdrasil.diff.tableLabel")} data-mode={mode}>
              {mode === "unified"
                ? unifiedRows(body.hunks, oldTotal).map((r, i) =>
                    r.kind === "gap" ? (
                      <div key={i} role="row" className="ygg-gap" data-testid="ygg-gap">
                        {t("yggdrasil.diff.collapsed", { count: r.hidden })}
                      </div>
                    ) : (
                      <div key={i} role="row" className={cn("ygg-row", OP_CLASS[r.line.op])} data-op={r.line.op}>
                        <span className="ygg-no">{r.line.old_no ?? ""}</span>
                        <span className="ygg-no">{r.line.new_no ?? ""}</span>
                        <span className="ygg-op">{MARK[r.line.op]}</span>
                        <span className="ygg-text">{r.line.text || " "}</span>
                      </div>
                    ),
                  )
                : splitRows(body.hunks, oldTotal).map((r, i) =>
                    r.kind === "gap" ? (
                      <div key={i} role="row" className="ygg-gap" data-testid="ygg-gap">
                        {t("yggdrasil.diff.collapsed", { count: r.hidden })}
                      </div>
                    ) : (
                      <div key={i} role="row" className="ygg-pair">
                        <Cell line={r.left} side="old" />
                        <Cell line={r.right} side="new" />
                      </div>
                    ),
                  )}
            </div>
          )}
          {body.truncated && (
            <p role="note" data-testid="ygg-truncated" className="mt-2 rounded-[var(--radius-sm)] bg-warning-soft px-3 py-2 text-[13px] text-warning">
              {t("yggdrasil.diff.truncated")}
            </p>
          )}
        </>
      )}
    </div>
  );
}

interface PanelProps {
  documentId: number;
  commitId: string;
  /** 되돌리기가 끝난 뒤(나무와 목록을 다시 불러오고 새 변경을 고른다) */
  onRestored: () => void | Promise<void>;
}

/** 오른쪽 칸: 선택한 변경의 정보, 차이, 되돌리기, 원본 받기, 자료 열기(FR102, FR107) */
export function DiffPanel({ documentId, commitId, onRestored }: PanelProps) {
  const { t, i18n } = useTranslation();
  const api = useApi();
  const [mode, setModeState] = useState<DiffMode>(readMode);
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const { data: diff, error, loading } = useLoad(() => api.getYggDiff({ document_id: documentId, to: commitId }), [api, documentId, commitId]);

  const setMode = (m: DiffMode) => {
    setModeState(m);
    saveMode(m);
  };

  if (loading && !diff) return <p className="p-4 text-sm text-t3" aria-busy>{t("common.loading")}</p>;
  if (error || !diff) {
    return (
      <p role="alert" className="p-4 text-sm text-danger">
        {t(errorKey(codeOf(error)))}
      </p>
    );
  }
  const c = diff.to;

  const restore = async () => {
    if (c.restore_version_no === null) return;
    setBusy(true);
    try {
      await api.restoreVersion(c.document_id, c.restore_version_no);
      toast.success(t("yggdrasil.restore.done", { id: c.id.slice(0, 7) }));
      setConfirm(false);
      await onRestored();
    } catch (e) {
      setConfirm(false);
      toast.error(t(errorKey(codeOf(e))), { duration: Infinity, closeButton: true });
    } finally {
      setBusy(false);
    }
  };

  return (
    <section aria-label={t("yggdrasil.diff.title")} className="ygg-diffpanel" data-testid="ygg-diffpanel">
      <header className="mb-3 space-y-1">
        <div className="flex flex-wrap items-center gap-2">
          <NodeMark commit={c} />
          <h2 className="min-w-0 flex-1 truncate text-sm font-semibold text-t1">{c.document_title}</h2>
          <code className="font-mono text-xs text-accent-text">{c.id}</code>
          {c.is_head && <span className="ygg-head">HEAD</span>}
        </div>
        <p className="text-[13px] text-t2">
          {commitSentence(t, c)}
        </p>
        <time dateTime={c.at} className="font-mono text-xs text-t3">
          {formatExact(c.at, i18n.language)}
        </time>
        {c.note && (
          <p className="break-anywhere font-mono text-xs text-t2" data-testid="ygg-diff-note">
            <span className="sr-only">{t("yggdrasil.history.note")}: </span>
            {c.note}
          </p>
        )}
        {c.recorded_at && (
          <p className="text-xs text-t3" data-testid="ygg-diff-recorded">
            {t("yggdrasil.history.recorded", { time: formatExact(c.recorded_at, i18n.language) })}
          </p>
        )}
      </header>

      <div className="mb-3 flex flex-wrap gap-2">
        {c.restore_version_no !== null && (
          <Button size="sm" variant="secondary" onClick={() => setConfirm(true)}>
            <RotateCcw className="size-3.5" aria-hidden />
            {t("yggdrasil.restore.button")}
          </Button>
        )}
        {c.has_original && (
          <Button asChild size="sm" variant="secondary">
            <a href={api.revisionOriginalUrl(c.document_id, c.id)} download>
              <Download className="size-3.5" aria-hidden />
              {t("yggdrasil.original")}
            </a>
          </Button>
        )}
        <Button asChild size="sm" variant="secondary">
          <Link to={`/documents/${c.document_id}`}>
            <ExternalLink className="size-3.5" aria-hidden />
            {t("yggdrasil.openDocument")}
          </Link>
        </Button>
        <div className="ml-auto flex gap-1" role="group" aria-label={t("yggdrasil.diff.modeLabel")}>
          <Button size="sm" variant={mode === "unified" ? "primary" : "secondary"} aria-pressed={mode === "unified"} onClick={() => setMode("unified")}>
            <Rows2 className="size-3.5" aria-hidden />
            {t("yggdrasil.diff.unified")}
          </Button>
          <Button size="sm" variant={mode === "split" ? "primary" : "secondary"} aria-pressed={mode === "split"} onClick={() => setMode("split")}>
            <Columns2 className="size-3.5" aria-hidden />
            {t("yggdrasil.diff.split")}
          </Button>
        </div>
      </div>

      <DiffView diff={diff} mode={mode} />

      <AlertDialog open={confirm} onOpenChange={setConfirm}>
        <AlertDialogContent>
          <AlertDialogTitle>{t("yggdrasil.restore.title", { id: c.id.slice(0, 7) })}</AlertDialogTitle>
          <AlertDialogDescription>{t("yggdrasil.restore.body")}</AlertDialogDescription>
          <div className="mt-6 flex justify-end gap-2">
            <AlertDialogCancel autoFocus>{t("common.cancel")}</AlertDialogCancel>
            <AlertDialogAction
              disabled={busy}
              onClick={(e) => {
                e.preventDefault();
                void restore();
              }}
            >
              {t("yggdrasil.restore.confirm")}
            </AlertDialogAction>
          </div>
        </AlertDialogContent>
      </AlertDialog>
    </section>
  );
}
