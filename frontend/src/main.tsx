import "pretendard/dist/web/variable/pretendardvariable-dynamic-subset.css";
import "@fontsource-variable/geist-mono";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./app/App";
import { loadTheme } from "./app/theme";
import { httpApi } from "./shared/api/http";
import type { Api } from "./shared/api/types";
import "./shared/i18n";
import "./index.css";

loadTheme();

async function pickApi(): Promise<Api> {
  // 서버 없이 화면만 볼 때: VITE_FAKE_API=1 npm run dev (가짜 서버는 이때만 내려받는다)
  if (import.meta.env.VITE_FAKE_API) {
    const { createDemoFake } = await import("./shared/api/fake");
    return createDemoFake();
  }
  return httpApi;
}

void pickApi().then((api) => {
  createRoot(document.getElementById("root")!).render(
    <StrictMode>
      <App api={api} />
    </StrictMode>,
  );
});
