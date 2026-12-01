import { useTranslation } from "react-i18next";
import "./code-body.css";

/** 본문 전체가 코드 블록 하나(```언어 ... ```)이면 언어와 코드를 돌려준다. 아니면 null. */
export function parseFencedCode(body: string): { lang: string; code: string } | null {
  const text = body.trim();
  const m = /^```([^\n`]*)\n([\s\S]*?)\n?```$/.exec(text);
  if (!m) return null;
  if (/^```/m.test(m[2])) return null; // 안에 또 다른 코드 블록이 있으면 일반 글이다
  return { lang: m[1].trim(), code: m[2] };
}

/** 코드 자료: 고정폭 글꼴과 줄 번호(FR104) */
export function CodeBody({ lang, code }: { lang: string; code: string }) {
  const { t } = useTranslation();
  const lines = code.split("\n");
  return (
    <div className="ygg-code" role="region" aria-label={t("yggdrasil.code.label")} data-testid="code-body" data-lang={lang}>
      {lang && <div className="border-b border-line-subtle px-3 py-1 text-[11px] text-t3">{lang}</div>}
      {lines.map((line, i) => (
        <div key={i} className="line">
          <span className="no" aria-hidden>
            {i + 1}
          </span>
          <span className="src">{line || " "}</span>
        </div>
      ))}
    </div>
  );
}
