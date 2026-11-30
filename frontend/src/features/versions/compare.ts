import type { DocumentDetail, VersionSnapshot } from "../../shared/api/types";

export type CompareField = "title" | "summary" | "keywords" | "category" | "body";
export const COMPARE_FIELDS: CompareField[] = ["title", "summary", "keywords", "category", "body"];

export interface CompareRow {
  field: CompareField;
  /** 그 버전의 값 */
  before: string;
  /** 지금의 값 */
  now: string;
  changed: boolean;
}

function text(snapshot: Pick<VersionSnapshot, "title" | "summary" | "keywords" | "category" | "body_markdown">, field: CompareField): string {
  switch (field) {
    case "title":
      return snapshot.title;
    case "summary":
      return snapshot.summary ?? "";
    case "keywords":
      return snapshot.keywords.join(", ");
    case "category":
      return snapshot.category ? (snapshot.category.path.length ? snapshot.category.path.map((p) => p.name) : [snapshot.category.name]).join(" > ") : "";
    case "body":
      return snapshot.body_markdown ?? "";
  }
}

/** 한 버전과 지금 상태를 항목별로 견준다(글자가 다르면 changed). 비교 라이브러리 없이 단순 비교만 한다. */
export function compareWithCurrent(snapshot: VersionSnapshot, current: DocumentDetail): CompareRow[] {
  // AI 정리가 남긴 버전에는 본문이 없다. 모르는 값을 "달라짐"으로 보이지 않게 그 줄은 뺀다.
  const fields = snapshot.body_markdown === undefined ? COMPARE_FIELDS.filter((f) => f !== "body") : COMPARE_FIELDS;
  return fields.map((field) => {
    const before = text(snapshot, field);
    const now = text(current, field);
    return { field, before, now, changed: before !== now };
  });
}
