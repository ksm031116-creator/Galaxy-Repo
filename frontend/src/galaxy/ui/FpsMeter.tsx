import { useTranslation } from "react-i18next";

export interface FpsReading {
  now: number;
  average: number;
  min: number;
  samples: number;
  meets: boolean;
}

interface Props {
  reading: FpsReading;
  starCount: number;
  renderer: string;
  windowSeconds: number;
}

export function FpsMeter({ reading, starCount, renderer, windowSeconds }: Props) {
  const { t } = useTranslation();
  const target = starCount >= 5000 ? 15 : 30;
  return (
    <aside className="galaxy-fps" aria-label={t("galaxy.fps.title")}>
      <strong>
        {t("galaxy.fps.title")} · {t("galaxy.fps.stars", { count: starCount })}
      </strong>
      <div className="galaxy-fps-big">{reading.now} fps</div>
      <div>
        {t("galaxy.fps.average", { seconds: Math.min(reading.samples, windowSeconds) })}: {reading.average.toFixed(1)} · {t("galaxy.fps.min")}: {reading.min}
      </div>
      <div className={reading.meets ? "galaxy-fps-ok" : "galaxy-fps-bad"}>
        {t("galaxy.fps.goal", { target })} → {reading.meets ? t("galaxy.fps.pass") : t("galaxy.fps.fail")}
      </div>
      <div className="galaxy-fps-gpu">
        {t("galaxy.fps.renderer")}: {renderer}
      </div>
    </aside>
  );
}
