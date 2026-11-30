import { lazy, Suspense } from "react";
import { useNavigate } from "react-router-dom";

// three.js 조각은 이 길에 들어올 때만 내려받는다.
const GalaxyPage = lazy(() => import("../galaxy").then((m) => ({ default: m.GalaxyPage })));

/** 전체 구조(은하) 화면을 앱의 길 안내에 잇는다. 별에서 자료를 열 때 화면을 새로 받지 않는다. */
export function GalaxyRoute() {
  const navigate = useNavigate();
  return (
    <Suspense fallback={null}>
      <GalaxyPage onOpenDocument={(id) => navigate(`/documents/${id}`)} />
    </Suspense>
  );
}
