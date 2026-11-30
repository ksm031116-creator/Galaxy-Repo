import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "../../components/ui/button";
import { DocRowSkeleton } from "../../components/doc-row";
import { useApi } from "../../shared/api/context";
import { codeOf, errorKey } from "../../shared/api/errors";
import { pollConfig, usePolling, useLoad } from "../../shared/hooks";
import { formatBytes, formatDate, formatExact } from "../../lib/format";

type Run = { kind: "idle" } | { kind: "running"; jobId: number } | { kind: "done" } | { kind: "failed"; code: string | null };

/** 소유자용: 백업 목록, 지금 백업, 복원 안내 */
export function BackupSection() {
  const { t, i18n } = useTranslation();
  const api = useApi();
  const list = useLoad(() => api.listBackups(), [api]);
  const [run, setRun] = useState<Run>({ kind: "idle" });
  const running = run.kind === "running";

  const start = async () => {
    setRun({ kind: "running", jobId: 0 });
    try {
      const { job_id } = await api.createBackup();
      setRun({ kind: "running", jobId: job_id });
    } catch (e) {
      setRun({ kind: "failed", code: codeOf(e) });
    }
  };

  usePolling(async () => {
    if (run.kind !== "running" || run.jobId === 0) return;
    try {
      const job = await api.getJob(run.jobId);
      if (job.status === "done") {
        await list.reload();
        setRun({ kind: "done" });
      } else if (job.status === "failed") {
        setRun({ kind: "failed", code: job.error_code });
      }
    } catch (e) {
      setRun({ kind: "failed", code: codeOf(e) });
    }
  }, running, pollConfig.intervalMs * 4); // 백업은 오래 걸려서 느리게 묻는다

  const items = list.data?.items ?? [];
  return (
    <section aria-labelledby="team-backups" data-testid="backups">
      <div className="mb-2 flex items-center justify-between gap-2">
        <h2 id="team-backups" className="text-base font-semibold leading-6 text-t1">
          {t("backups.title")}
        </h2>
        <Button variant="secondary" disabled={running} onClick={() => void start()}>
          {running ? t("backups.running") : t("backups.now")}
        </Button>
      </div>
      {run.kind === "done" && (
        <p role="status" className="mb-2 text-sm text-t2">
          {t("backups.done")}
        </p>
      )}
      {run.kind === "failed" && (
        <p role="alert" className="mb-2 text-sm text-danger">
          {t("backups.failed")} {run.code ? t(errorKey(run.code)) : null}
        </p>
      )}
      {list.loading && !list.data ? (
        <DocRowSkeleton />
      ) : list.error && !list.data ? (
        <p role="alert" className="py-4 text-sm text-danger">
          {t(errorKey(codeOf(list.error)))}
        </p>
      ) : items.length === 0 ? (
        <p className="py-4 text-sm text-t3">{t("backups.empty")}</p>
      ) : (
        <table className="w-full text-left text-[13px]">
          <tbody className="divide-y divide-line-subtle">
            {items.map((b) => (
              <tr key={b.name}>
                <td className="py-2 font-mono text-t1">{b.name}</td>
                <td className="py-2 text-right font-mono text-t2">{formatBytes(b.size_bytes)}</td>
                <td className="py-2 text-right font-mono text-xs text-t3" title={formatExact(b.created_at, i18n.language)}>
                  {formatDate(b.created_at, i18n.language)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <p className="mt-2 text-xs text-t3">{t("backups.restoreNote")}</p>
    </section>
  );
}
