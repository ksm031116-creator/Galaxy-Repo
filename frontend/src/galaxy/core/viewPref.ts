// 3차원 은하 / 2차원 계층 보기 가운데 마지막에 고른 것을 기억한다. 저장소를 못 쓰는 환경(사생활 보호 창 등)에서도 오류 없이 돈다.
export type GalaxyView = "3d" | "2d";

export const VIEW_KEY = "galaxy-view";

type Reader = Pick<Storage, "getItem">;
type Writer = Pick<Storage, "setItem">;

function defaultStorage(): Storage | null {
  try {
    return typeof window === "undefined" ? null : window.localStorage;
  } catch {
    return null;
  }
}

export function readView(storage: Reader | null = defaultStorage()): GalaxyView {
  try {
    return storage?.getItem(VIEW_KEY) === "2d" ? "2d" : "3d";
  } catch {
    return "3d";
  }
}

export function saveView(view: GalaxyView, storage: Writer | null = defaultStorage()): void {
  try {
    storage?.setItem(VIEW_KEY, view);
  } catch {
    // 저장하지 못해도 화면은 그대로 쓴다
  }
}
