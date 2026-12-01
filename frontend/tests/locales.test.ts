import { describe, expect, it } from "vitest";
import { resources } from "../src/shared/i18n";
import { AUDIT_ACTIONS } from "../src/pages/HistoryPage";
import ko from "../src/locales/ko/common.json";

function keys(obj: Record<string, unknown>, prefix = ""): string[] {
  return Object.entries(obj).flatMap(([k, v]) =>
    typeof v === "object" && v !== null ? keys(v as Record<string, unknown>, `${prefix}${k}.`) : [`${prefix}${k}`],
  );
}

describe("locales", () => {
  // 한국어에 있는 키가 다른 언어에 빠졌는지 찾는다(설계 §11, NFR08)
  for (const [lang, namespaces] of Object.entries(resources)) {
    it(`${lang} has every key that ko has`, () => {
      for (const [ns, base] of Object.entries(resources.ko)) {
        const have = new Set(keys(((namespaces as unknown as Record<string, Record<string, unknown>>)[ns] ?? {})));
        const missing = keys(base).filter((k) => !have.has(k));
        expect(missing).toEqual([]);
      }
    });

    it(`${lang} has no extra keys that ko lacks`, () => {
      const base = new Set(keys(ko));
      const extra = keys(namespacesOf(lang)).filter((k) => !base.has(k));
      expect(extra).toEqual([]);
    });
  }
});

function namespacesOf(lang: string): Record<string, unknown> {
  return (resources as unknown as Record<string, { common: Record<string, unknown> }>)[lang].common;
}

const sources = import.meta.glob("../src/**/*.{ts,tsx}", { query: "?raw", import: "default", eager: true }) as Record<string, string>;

describe("source code and locale files agree", () => {
  const koKeys = new Set(keys(ko));
  const namespaces = Object.keys(ko).join("|");
  const literal = new RegExp(`["'\`]((?:${namespaces})\\.[A-Za-z0-9_.]+)["'\`]`, "g");

  it("every translation key written in code exists in the Korean file", () => {
    const missing: string[] = [];
    for (const [path, text] of Object.entries(sources)) {
      if (path.endsWith("/shared/api/errors.ts")) continue; // 서버 오류 코드 목록(문구 키가 아니다)
      for (const m of text.matchAll(literal)) if (!koKeys.has(m[1]) && !(AUDIT_ACTIONS as readonly string[]).includes(m[1])) missing.push(`${path}: ${m[1]}`);
    }
    expect(missing).toEqual([]);
  });

  it("every dynamically built key has all its variants", () => {
    const want = [
      ...["queued", "converting", "indexing", "analyzing", "waiting_ai", "done", "convert_failed", "ai_failed"].map((s) => `status.${s}`),
      ...["file", "url", "memo", "paper"].map((s) => `kind.${s}`),
      ...["created", "duplicate", "in_trash", "rejected"].map((s) => `home.upload.${s}`),
      ...["setup_pending", "pending", "approved", "rejected", "suspended", "deleted"].map((s) => `team.status.${s}`),
      ...["owner", "member"].map((s) => `team.role.${s}`),
      ...["member_daily_tokens", "team_daily_tokens", "per_request_tokens"].map((s) => `team.settings.${s}`),
      ...["notNumber", "tooSmall", "tooLarge", "perRequestOverMember", "memberOverTeam"].map((s) => `team.settings.errors.${s}`),
      ...["analyze", "category_review", "revert", "reanalyze"].map((s) => `changes.kind.${s}`),
      ...["document_analyzed", "category_reviewed", "change_set_reverted"].map((s) => `changes.summary.${s}`),
      ...["uncategorized", "merged", "ancestor"].map((s) => `trash.categoryMoved.${s}`),
      "versions.notes.version_category_missing",
      ...["created", "edited", "analyzed", "revision_uploaded", "restored", "reverted"].map((s) => `yggdrasil.action.${s}`),
      ...["title", "summary", "keywords", "category", "body_markdown", "original"].map((s) => `yggdrasil.field.${s}`),
      ...["person", "ai", "restore"].map((s) => `yggdrasil.legend.${s}`),
      ...["user", "ai", "system"].map((s) => `yggdrasil.actorKind.${s}`),
      ...["commit.not_found", "revision.unchanged", "revision.no_original"].map((s) => `errors.${s}`),
      ...["user", "ai", "system"].map((s) => `audit.actorKind.${s}`),
      // 변경 로그 행동 코드는 점(.) 대신 밑줄(_)로 적는다
      ...AUDIT_ACTIONS.map((a) => `audit.actions.${a.replace(".", "_")}`),
    ];
    expect(want.filter((k) => !koKeys.has(k))).toEqual([]);
  });

  it("no Korean sentence is written directly in screen code (only in locale files)", () => {
    const offenders: string[] = [];
    for (const [path, text] of Object.entries(sources)) {
      if (path.endsWith("/shared/api/fake.ts")) continue; // 가짜 서버의 예시 자료
      if (path.endsWith("/galaxy/core/fake.ts")) continue; // 은하 성능 시험용 가짜 별 이름
      const code = text.replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[^:"'`\\])\/\/.*$/gm, "$1");
      if (/[가-힣]/.test(code)) offenders.push(path);
    }
    expect(offenders).toEqual([]);
  });
});
