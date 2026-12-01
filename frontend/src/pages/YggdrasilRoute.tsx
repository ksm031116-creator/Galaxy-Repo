import { lazy, Suspense } from "react";

// 나무 그림과 차이 보기는 이 길에 들어올 때만 내려받는다.
const YggdrasilPage = lazy(() => import("../yggdrasil/YggdrasilPage").then((m) => ({ default: m.YggdrasilPage })));

/** Yggdrasil Diff(`/yggdrasil`)를 앱의 길 안내에 잇는다. */
export function YggdrasilRoute() {
  return (
    <Suspense fallback={null}>
      <YggdrasilPage />
    </Suspense>
  );
}
