// 접을 수 있는 상자(범례 등)의 접힘 상태를 화면마다 따로 기억한다. 저장소를 못 쓰는 환경(사생활 보호 창 등)에서도 오류 없이 돈다.
import { useCallback, useState } from "react";

type Reader = Pick<Storage, "getItem">;
type Writer = Pick<Storage, "setItem">;

function defaultStorage(): Storage | null {
  try {
    return typeof window === "undefined" ? null : window.localStorage;
  } catch {
    return null;
  }
}

export function readCollapsed(key: string, storage: Reader | null = defaultStorage()): boolean {
  try {
    return storage?.getItem(key) === "1";
  } catch {
    return false;
  }
}

export function saveCollapsed(key: string, collapsed: boolean, storage: Writer | null = defaultStorage()): void {
  try {
    storage?.setItem(key, collapsed ? "1" : "0");
  } catch {
    // 저장하지 못해도 화면은 그대로 쓴다
  }
}

/** 기억된 접힘 상태와 뒤집기 함수. 처음 값은 저장소에서 읽는다(없으면 펼침). */
export function useCollapsed(key: string): [boolean, () => void] {
  const [collapsed, setCollapsed] = useState(() => readCollapsed(key));
  const toggle = useCallback(() => {
    setCollapsed((prev) => {
      saveCollapsed(key, !prev);
      return !prev;
    });
  }, [key]);
  return [collapsed, toggle];
}
