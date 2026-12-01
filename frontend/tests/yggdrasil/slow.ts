// 화면 전체를 그리는 시험은 다른 시험과 함께 돌면 느려질 수 있어(느린 컴퓨터, 필요할 때만 불러오는 화면) 기다리는 시간을 넉넉히 둔다.
import { configure } from "@testing-library/react";
import { vi } from "vitest";

configure({ asyncUtilTimeout: 15000 });
vi.setConfig({ testTimeout: 60000 });
