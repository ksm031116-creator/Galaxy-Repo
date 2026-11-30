import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { AlertCircle, Check, CopyCheck, Loader2, Trash, UploadCloud, XCircle, type LucideIcon } from "lucide-react";
import { Button } from "../../components/ui/button";
import { cn } from "../../lib/utils";
import { useApi } from "../../shared/api/context";
import { codeOf, errorKey, isNetworkError } from "../../shared/api/errors";
import type { UploadResultKind } from "../../shared/api/types";
import { useWindowDrop } from "../useWindowDrop";

type EntryState = "uploading" | UploadResultKind | "failed";
interface Entry {
  id: number;
  name: string;
  state: EntryState;
  docId?: number;
  code?: string | null;
  file: File;
}

const STATE_ICON: Record<EntryState, LucideIcon> = {
  uploading: Loader2,
  created: Check,
  duplicate: CopyCheck,
  in_trash: Trash,
  rejected: XCircle,
  failed: AlertCircle,
};

let entrySeq = 0;

/** 끌어다 놓기 영역 + 파일 선택 + 창 전체 드롭 + 파일별 결과 목록 */
export function UploadArea({ onUploaded }: { onUploaded: () => void }) {
  const { t } = useTranslation();
  const api = useApi();
  const [entries, setEntries] = useState<Entry[]>([]);
  const picker = useRef<HTMLInputElement>(null);

  const patch = (id: number, change: Partial<Entry>) => setEntries((list) => list.map((e) => (e.id === id ? { ...e, ...change } : e)));

  const upload = async (files: File[], replaceId?: number) => {
    if (!files.length) return;
    const mine: Entry[] = files.map((file) => ({ id: ++entrySeq, name: file.name, state: "uploading", file }));
    setEntries((list) => [...mine, ...list.filter((e) => e.id !== replaceId)].slice(0, 20));
    try {
      const { items } = await api.uploadFiles(files);
      mine.forEach((entry, i) => {
        const r = items[i];
        if (!r) return patch(entry.id, { state: "failed" });
        patch(entry.id, { state: r.result, docId: r.document?.id, code: r.error_code });
        if (r.result === "created") toast.success(`${t("home.upload.created")}: ${r.file_name}`);
        else if (r.result === "rejected") toast.error(`${r.file_name}: ${t(errorKey(r.error_code))}`, { duration: Infinity, closeButton: true });
        else toast.warning(`${r.file_name}: ${t(`home.upload.${r.result}`)}`);
      });
      onUploaded();
    } catch (e) {
      const code = codeOf(e);
      mine.forEach((entry) => patch(entry.id, { state: "failed", code }));
      toast.error(t(isNetworkError(e) ? "errors.network" : errorKey(code)), { duration: Infinity, closeButton: true });
    }
  };

  const dragging = useWindowDrop((files) => void upload(files));

  return (
    <div className="flex h-full flex-col gap-3">
      <div
        className="flex min-h-40 flex-1 flex-col items-center justify-center gap-2 rounded-[var(--radius-md)] border border-dashed border-line-strong bg-bg1 p-4 text-center"
        data-testid="dropzone"
      >
        <UploadCloud className="size-8 text-t3" aria-hidden />
        <p className="text-sm font-medium text-t1">{t("home.drop.title")}</p>
        <p className="text-xs text-t3">{t("home.drop.formats")}</p>
        <Button variant="secondary" onClick={() => picker.current?.click()}>
          {t("home.drop.pick")}
        </Button>
        <input
          ref={picker}
          type="file"
          multiple
          hidden
          aria-label={t("home.drop.pickLabel")}
          onChange={(e) => {
            void upload(Array.from(e.target.files ?? []));
            e.target.value = "";
          }}
        />
      </div>

      {entries.length > 0 && (
        <ul aria-label={t("home.drop.listLabel")} className="space-y-1">
          {entries.slice(0, 5).map((e) => {
            const Icon = STATE_ICON[e.state];
            const label = e.state === "uploading" ? t("home.drop.uploading") : e.state === "failed" ? t("home.upload.failed") : t(`home.upload.${e.state}`);
            const bad = e.state === "rejected" || e.state === "failed";
            return (
              <li key={e.id} className="flex items-center gap-2 text-[13px]">
                <Icon className={cn("size-4 shrink-0", e.state === "uploading" && "animate-spin", bad ? "text-danger" : e.state === "created" ? "text-success" : "text-t3")} aria-hidden />
                <span className="break-anywhere min-w-0 flex-1 truncate font-mono text-xs text-t2">{e.name}</span>
                {e.state === "uploading" && <span className="h-1 w-16 overflow-hidden rounded bg-bg4"><span className="block h-full w-1/2 animate-pulse bg-accent" /></span>}
                <span className={cn("shrink-0 text-xs", bad ? "text-danger" : "text-t3")}>
                  {label}
                  {e.state === "rejected" && e.code ? ` (${t(errorKey(e.code))})` : ""}
                </span>
                {(e.state === "duplicate" || e.state === "in_trash") && e.docId && (
                  <Link to={`/documents/${e.docId}`} className="shrink-0 text-xs text-accent-text underline">
                    {t("home.upload.openExisting")}
                  </Link>
                )}
                {e.state === "failed" && (
                  <Button size="sm" variant="ghost" onClick={() => void upload([e.file], e.id)}>
                    {t("common.retry")}
                  </Button>
                )}
              </li>
            );
          })}
        </ul>
      )}

      {dragging && (
        <div
          role="status"
          data-testid="drop-overlay"
          className="pointer-events-none fixed inset-0 z-40 grid place-items-center border-2 border-accent bg-[color-mix(in_srgb,var(--accent)_16%,var(--bg-0))]"
        >
          <div className="flex flex-col items-center gap-2 text-t1">
            <UploadCloud className="size-12 text-accent-text" aria-hidden />
            <p className="text-xl font-semibold">{t("home.drop.overlay")}</p>
            <p className="text-sm text-t2">{t("home.drop.overlayHelp")}</p>
          </div>
        </div>
      )}
    </div>
  );
}
