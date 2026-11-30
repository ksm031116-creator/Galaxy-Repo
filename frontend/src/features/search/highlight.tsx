import type { ReactNode } from "react";

/** 검색어의 낱말이 들어 있는 곳을 표시한다. 노란색이 아니라 포인트색 배경 + 밑줄을 쓴다. */
export function highlight(text: string, query: string): ReactNode {
  const words = Array.from(new Set(query.split(/\s+/).filter((w) => w.length > 0)));
  if (!words.length) return text;
  const escaped = words.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const re = new RegExp(`(${escaped.join("|")})`, "gi");
  return text.split(re).map((part, i) =>
    i % 2 === 1 ? (
      <mark key={i} className="rounded-[2px] bg-accent-soft text-t1 underline decoration-accent-text underline-offset-2">
        {part}
      </mark>
    ) : (
      part
    ),
  );
}
