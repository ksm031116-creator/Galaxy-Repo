// three.js 를 가리는 얇은 약속. 화면(React)과 계산(core)은 이것만 안다. 테스트는 가짜 엔진을 끼울 수 있다.
import type { HighlightState } from "./core/highlight";
import type { StarModel } from "./core/model";
import type { Galaxy, GalaxyLabel } from "./core/types";

export interface EngineCallbacks {
  /** index -1 이면 호버 해제. x, y 는 캔버스 안 픽셀(별의 화면 위치). */
  onHover(index: number, x: number, y: number): void;
  /** 클릭: 별 번호, 빈 곳이면 -1 */
  onSelect(index: number): void;
  onLabels(labels: GalaxyLabel[]): void;
  /** 연속 그리기 모드(데모)일 때만 1초마다 */
  onFps(fps: number): void;
  onBloomAutoOff(): void;
  onContextLost(): void;
}

export interface EngineOptions {
  reducedMotion: boolean;
  /** true 면 멈춰 있어도 매 프레임 그린다(프레임 측정용) */
  continuous: boolean;
  callbacks: EngineCallbacks;
}

export interface GalaxyEngine {
  /** 별 자료를 넣는다. 위치는 model.positions(서버 값) 그대로 쓴다. */
  setData(galaxy: Galaxy, model: StarModel): void;
  setHighlight(state: HighlightState): void;
  frameAll(): void;
  /** 주어진 별들이 모두 보이게 카메라를 날린다 */
  frameStars(indices: ArrayLike<number>): void;
  /** 멀리 있는 "처리 중" 별들의 고리가 보이게 카메라를 날린다 */
  framePending(): void;
  focusStar(index: number): void;
  zoomBy(factor: number): void;
  orbit(dAzimuth: number, dPolar: number): void;
  setBloom(on: boolean): Promise<void>;
  setReducedMotion(on: boolean): void;
  setContinuous(on: boolean): void;
  rendererName(): string;
  dispose(): void;
}
