import "@testing-library/jest-dom/vitest";
import { cleanup, configure } from "@testing-library/react";
import { afterEach } from "vitest";
import "../src/shared/i18n";
import { pollConfig } from "../src/shared/hooks";

// 상태 확인 간격을 줄여 시험이 빨리 돈다
pollConfig.intervalMs = 25;
pollConfig.statusMs = 25;
// 느린 컴퓨터에서도 흔들리지 않도록 기다리는 시간을 넉넉히 둔다
configure({ asyncUtilTimeout: 4000 });

// jsdom 에 없는 것들 (cmdk, Radix 가 쓴다)
class RO {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= RO as unknown as typeof ResizeObserver;
Element.prototype.scrollIntoView ??= () => {};
Element.prototype.hasPointerCapture ??= () => false;
Element.prototype.setPointerCapture ??= () => {};
Element.prototype.releasePointerCapture ??= () => {};

afterEach(() => cleanup());
