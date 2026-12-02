// 은하 타임랩스(FR119) 막대: 재생·멈춤, 날짜 막대, 지금 날짜와 별 수, 끄기.
import { useTranslation } from "react-i18next";

/** 날짜 막대의 눈금 수(진행 0~1 을 이만큼 나눈다) */
export const TIMELAPSE_STEPS = 1000;

interface Props {
  playing: boolean;
  /** 0~1 */
  progress: number;
  /** 지금 기준 날짜(예: "2025년 9월") */
  date: string;
  /** 지금까지 태어난 별 수(읽기 좋게 바꾼 글자) */
  count: string;
  onPlay(): void;
  onPause(): void;
  onSeek(progress: number): void;
  onClose(): void;
}

export function TimelapseBar({ playing, progress, date, count, onPlay, onPause, onSeek, onClose }: Props) {
  const { t } = useTranslation();
  const status = t("galaxy.timelapse.status", { date, n: count });
  return (
    <div className="galaxy-timelapse" role="group" aria-label={t("galaxy.timelapse.label")}>
      {playing ? (
        <button type="button" className="galaxy-btn" onClick={onPause}>
          {t("galaxy.timelapse.pause")}
        </button>
      ) : (
        <button type="button" className="galaxy-btn galaxy-primary" onClick={onPlay}>
          {progress >= 1 ? t("galaxy.timelapse.replay") : t("galaxy.timelapse.play")}
        </button>
      )}
      <input
        type="range"
        min={0}
        max={TIMELAPSE_STEPS}
        step={1}
        value={Math.round(progress * TIMELAPSE_STEPS)}
        aria-label={t("galaxy.timelapse.slider")}
        aria-valuetext={status}
        onChange={(e) => onSeek(Number(e.target.value) / TIMELAPSE_STEPS)}
      />
      <span className="galaxy-timelapse-status">{status}</span>
      <button type="button" className="galaxy-btn" aria-label={t("galaxy.timelapse.close")} title={t("galaxy.timelapse.close")} onClick={onClose}>
        ✕
      </button>
    </div>
  );
}
