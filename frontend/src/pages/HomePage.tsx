import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { fetchHealth, type HealthStatus } from "../shared/api/health";

export function HomePage({ loadHealth = fetchHealth }: { loadHealth?: () => Promise<HealthStatus> }) {
  const { t } = useTranslation();
  const [status, setStatus] = useState<HealthStatus | "checking">("checking");

  useEffect(() => {
    let active = true;
    void loadHealth().then((s) => active && setStatus(s));
    return () => {
      active = false;
    };
  }, [loadHealth]);

  const color = status === "ok" ? "text-ok" : status === "checking" ? "text-muted" : "text-error";
  return (
    <main className="mx-auto max-w-xl p-8">
      <h1 className="text-2xl font-bold">{t("app.title")}</h1>
      <p role="status" className={`mt-4 rounded bg-surface p-4 ${color}`}>
        {t(`health.${status}`)}
      </p>
    </main>
  );
}
