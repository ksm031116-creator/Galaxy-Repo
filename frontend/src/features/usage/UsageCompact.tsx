import { useTranslation } from "react-i18next";
import { Gauge } from "lucide-react";
import { useApi } from "../../shared/api/context";
import { useLoad, usePolling, pollConfig } from "../../shared/hooks";

const nf = (n: number, lang: string) => new Intl.NumberFormat(lang).format(n);

/** 지금 계정이 오늘 쓸 수 있는 AI 양(AI03~AI07). 사이드바에 작게 보인다. */
export function UsageCompact() {
  const { t, i18n } = useTranslation();
  const api = useApi();
  const usage = useLoad(() => api.getUsage(), [api]);
  usePolling(usage.reload, true, pollConfig.intervalMs * 15);
  const me = usage.data?.me;
  if (!me) return null;
  const pct = me.limit_per_day ? Math.min(100, Math.round((me.used_today / me.limit_per_day) * 100)) : 0;
  const low = !me.unlimited && me.remaining !== null && me.limit_per_day !== null && me.remaining / me.limit_per_day < 0.1;
  return (
    <div data-testid="usage-compact" className="mt-3 rounded-[var(--radius-sm)] border border-line-subtle bg-bg2 px-2 py-2 text-xs">
      <p className="flex items-center gap-1 text-t3">
        <Gauge className="size-3.5" aria-hidden />
        {t("usage.title")}
      </p>
      {me.unlimited ? (
        <p className="mt-1 text-t1">{t("usage.unlimited")}</p>
      ) : (
        <>
          <p className={`mt-1 font-mono ${low ? "text-warning" : "text-t1"}`}>
            {t("usage.remaining", { remaining: nf(me.remaining ?? 0, i18n.language), limit: nf(me.limit_per_day ?? 0, i18n.language) })}
          </p>
          <div role="progressbar" aria-label={t("usage.title")} aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct} className="mt-1 h-1.5 overflow-hidden rounded-full bg-bg4">
            <div className={`h-full ${low ? "bg-warning" : "bg-accent"}`} style={{ width: `${pct}%` }} />
          </div>
          {(me.remaining ?? 0) <= 0 && <p className="mt-1 text-warning">{t("usage.exhausted")}</p>}
        </>
      )}
    </div>
  );
}
