import { lazy, Suspense } from "react";
import { HomePage } from "../pages/HomePage";

// three.js 는 은하 화면을 열 때만 내려받는다.
const GalaxyPage = lazy(() => import("../galaxy").then((m) => ({ default: m.GalaxyPage })));

export function App() {
  if (window.location.pathname === "/galaxy") {
    return (
      <Suspense fallback={null}>
        <GalaxyPage />
      </Suspense>
    );
  }
  return <HomePage />;
}
