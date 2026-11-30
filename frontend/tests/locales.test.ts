import { describe, expect, it } from "vitest";
import { resources } from "../src/shared/i18n";

function keys(obj: Record<string, unknown>, prefix = ""): string[] {
  return Object.entries(obj).flatMap(([k, v]) =>
    typeof v === "object" && v !== null ? keys(v as Record<string, unknown>, `${prefix}${k}.`) : [`${prefix}${k}`],
  );
}

describe("locales", () => {
  // 한국어에 있는 키가 다른 언어에 빠졌는지 찾는다(설계 §11, NFR08)
  for (const [lang, namespaces] of Object.entries(resources)) {
    it(`${lang} has every key that ko has`, () => {
      for (const [ns, ko] of Object.entries(resources.ko)) {
        const have = new Set(keys(((namespaces as unknown as Record<string, Record<string, unknown>>)[ns] ?? {})));
        const missing = keys(ko).filter((k) => !have.has(k));
        expect(missing).toEqual([]);
      }
    });
  }
});
