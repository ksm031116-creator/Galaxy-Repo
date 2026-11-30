const KEY = "ga-theme";

/** 저장된 테마를 불러온다. 저장소를 못 쓰는 환경에서도 화면은 그대로 뜬다. */
export function loadTheme(): void {
  try {
    const saved = localStorage.getItem(KEY);
    if (saved === "light" || saved === "dark") document.documentElement.dataset.theme = saved;
  } catch {
    /* 저장소를 못 쓰면 기본(다크) */
  }
}

export function toggleTheme(): void {
  const next = document.documentElement.dataset.theme === "light" ? "dark" : "light";
  document.documentElement.dataset.theme = next;
  try {
    localStorage.setItem(KEY, next);
  } catch {
    /* 무시 */
  }
}
