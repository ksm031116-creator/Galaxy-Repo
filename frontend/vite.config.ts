/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  test: {
    environment: "jsdom",
    globals: true,
    testTimeout: 20000,
    // 시험 파일이 많아져 동시에 너무 많이 돌면 시간 초과로 흔들려서 동시 실행 수를 제한한다
    maxWorkers: 4,
    setupFiles: ["tests/setup.ts"],
    include: ["tests/**/*.test.{ts,tsx}"],
  },
});
