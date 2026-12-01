import { useTranslation } from "react-i18next";
import { formatBytes } from "../../lib/format";
import type { YggStorage } from "../../shared/api/types";

/** 저장 공간 카드(FR106): 뿌리 근처에 둔다. */
export function StorageCard({ storage }: { storage: YggStorage }) {
  const { t } = useTranslation();
  const pct = Math.round(storage.saved_ratio * 100);
  return (
    <section aria-label={t("yggdrasil.storage.title")} className="ygg-storage" data-testid="ygg-storage">
      <h2 className="text-xs font-semibold text-t1">{t("yggdrasil.storage.title")}</h2>
      <dl className="mt-1 grid grid-cols-2 gap-x-3 gap-y-0.5 text-xs">
        <dt className="text-t3">{t("yggdrasil.storage.raw")}</dt>
        <dd className="text-right font-mono text-t2">{formatBytes(storage.raw_bytes)}</dd>
        <dt className="text-t3">{t("yggdrasil.storage.stored")}</dt>
        <dd className="text-right font-mono text-t2">{formatBytes(storage.stored_bytes)}</dd>
        <dt className="text-t3">{t("yggdrasil.storage.saved")}</dt>
        <dd className="text-right font-mono text-success">{t("yggdrasil.storage.percent", { value: pct })}</dd>
        <dt className="text-t3">{t("yggdrasil.storage.objects")}</dt>
        <dd className="text-right font-mono text-t2">{t("yggdrasil.storage.objectsValue", { total: storage.objects, full: storage.full_objects, delta: storage.delta_objects })}</dd>
        <dt className="text-t3">{t("yggdrasil.storage.dedup")}</dt>
        <dd className="text-right font-mono text-t2">{storage.deduplicated}</dd>
      </dl>
      <p className="mt-1.5 text-[11px] leading-4 text-t3">{t("yggdrasil.storage.why")}</p>
    </section>
  );
}
