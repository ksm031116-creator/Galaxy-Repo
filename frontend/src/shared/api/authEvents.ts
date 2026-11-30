// 로그인이 풀렸다는 신호(401 auth.required)를 화면 전체에 알리는 작은 알림 통로.
const listeners = new Set<() => void>();

export function onAuthRequired(fn: () => void): () => void {
  listeners.add(fn);
  return () => {
    listeners.delete(fn);
  };
}

export function emitAuthRequired(): void {
  for (const fn of [...listeners]) fn();
}
