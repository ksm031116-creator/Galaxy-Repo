// useLoad: 불러오기 대상(deps)이 바뀌면 이전 대상의 오류를 남기지 않는다(카테고리를 바꾸면 이전 카테고리의 오류가 잠깐 남던 버그)
import { act, renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { useLoad } from "../src/shared/hooks";

describe("useLoad", () => {
  it("새로 불러오기를 시작하면 이전 오류를 비우고, 새 결과가 오면 그것을 보여 준다", async () => {
    let release: (v: string) => void = () => {};
    const { result, rerender } = renderHook(({ key }: { key: string }) => useLoad(() => (key === "a" ? Promise.reject(new Error("a failed")) : new Promise<string>((r) => (release = r))), [key]), { initialProps: { key: "a" } });
    await waitFor(() => expect(result.current.error).toBeInstanceOf(Error));
    rerender({ key: "b" });
    expect(result.current.loading).toBe(true);
    expect(result.current.error).toBeNull();
    await act(async () => release("b ok"));
    expect(result.current.data).toBe("b ok");
    expect(result.current.error).toBeNull();
  });

  it("조용히 다시 불러오기(reload)는 오류를 그대로 두었다가 결과로 바꾼다", async () => {
    let fail = true;
    const { result } = renderHook(() => useLoad(() => (fail ? Promise.reject(new Error("x")) : Promise.resolve(1)), []));
    await waitFor(() => expect(result.current.error).toBeInstanceOf(Error));
    fail = false;
    await act(async () => result.current.reload());
    expect(result.current.error).toBeNull();
    expect(result.current.data).toBe(1);
  });
});
