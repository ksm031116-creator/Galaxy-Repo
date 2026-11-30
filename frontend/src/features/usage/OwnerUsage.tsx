import { useTranslation } from "react-i18next";
import { DocRowSkeleton } from "../../components/doc-row";
import { useApi } from "../../shared/api/context";
import { codeOf, errorKey } from "../../shared/api/errors";
import { useLoad } from "../../shared/hooks";

/** 소유자용: 팀 전체와 계정별 오늘·이번 주 사용량 */
export function OwnerUsage() {
  const { t, i18n } = useTranslation();
  const api = useApi();
  const usage = useLoad(() => api.getUsage(), [api]);
  const nf = (n: number) => new Intl.NumberFormat(i18n.language).format(n);
  const u = usage.data;
  return (
    <section aria-labelledby="team-usage">
      <h2 id="team-usage" className="mb-2 text-base font-semibold leading-6 text-t1">
        {t("usage.ownerTitle")}
      </h2>
      {usage.loading && !u ? (
        <DocRowSkeleton />
      ) : usage.error && !u ? (
        <p role="alert" className="py-4 text-sm text-danger">
          {t(errorKey(codeOf(usage.error)))}
        </p>
      ) : u && u.team && u.by_account ? (
        <>
          <p data-testid="team-usage" className="mb-2 text-sm text-t2">
            {t("usage.team", { used: nf(u.team.used_today), limit: nf(u.team.limit_per_day) })}
          </p>
          <table className="w-full text-left text-[13px]">
            <thead className="text-xs text-t3">
              <tr>
                <th className="py-1 font-normal">{t("team.colId")}</th>
                <th className="py-1 text-right font-normal">{t("usage.today")}</th>
                <th className="py-1 text-right font-normal">{t("usage.week")}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line-subtle">
              {u.by_account.map((r) => (
                <tr key={r.account.id} data-account={r.account.login_id}>
                  <td className="py-2 font-mono text-t1">
                    {r.account.login_id} <span className="font-sans text-xs text-t3">{t(`team.role.${r.account.role === "owner" ? "owner" : "member"}`)}</span>
                  </td>
                  <td className="py-2 text-right font-mono text-t2">{nf(r.used_today)}</td>
                  <td className="py-2 text-right font-mono text-t2">{nf(r.used_week)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      ) : null}
    </section>
  );
}
