import { describe, expect, it } from "vitest";
import { buildTree, breadcrumb, visibleNodes } from "../src/features/categories/tree";
import type { Category } from "../src/shared/api/types";

function cat(id: number, parent_id: number | null, name: string, document_count = 0, extra: Partial<Category> = {}): Category {
  return { id, parent_id, name, description: null, depth: 1, color_index: id, document_count, is_new: false, is_uncategorized: false, ...extra };
}

// 마케팅(2) > 브랜드(3,5) > 사례(1,7) > 해외(4)   /  자연과학(6)  /  미분류(0)
const flat: Category[] = [
  cat(1, null, "미분류", 4, { is_uncategorized: true }),
  cat(2, null, "마케팅", 2),
  cat(3, 2, "브랜드", 5),
  cat(4, 3, "사례", 1, { is_new: true }),
  cat(5, 4, "해외", 7),
  cat(6, null, "자연과학", 0),
];

describe("buildTree", () => {
  it("nests categories by parent_id up to four levels, with the uncategorized node last", () => {
    const roots = buildTree(flat);
    expect(roots.map((n) => n.category.name)).toEqual(["마케팅", "자연과학", "미분류"]);
    const brand = roots[0].children[0];
    const case_ = brand.children[0];
    const abroad = case_.children[0];
    expect([roots[0].level, brand.level, case_.level, abroad.level]).toEqual([1, 2, 3, 4]);
    expect(abroad.children).toEqual([]);
  });

  it("totals own count plus every descendant", () => {
    const [mkt] = buildTree(flat);
    expect(mkt.category.document_count).toBe(2);
    expect(mkt.total).toBe(2 + 5 + 1 + 7);
    expect(mkt.children[0].total).toBe(5 + 1 + 7);
    expect(mkt.children[0].children[0].children[0].total).toBe(7);
  });

  it("keeps the server order among siblings and treats a missing parent as a root", () => {
    const roots = buildTree([cat(10, 99, "고아"), cat(11, null, "둘째"), cat(12, 11, "b"), cat(13, 11, "a")]);
    expect(roots.map((n) => n.category.name)).toEqual(["고아", "둘째"]);
    expect(roots[1].children.map((n) => n.category.name)).toEqual(["b", "a"]);
  });

  it("does not loop forever when the data has a cycle", () => {
    const roots = buildTree([cat(1, 2, "a"), cat(2, 1, "b"), cat(3, null, "ok")]);
    expect(roots.map((n) => n.category.name)).toContain("ok");
  });

  it("returns an empty tree for an empty list", () => {
    expect(buildTree([])).toEqual([]);
  });
});

describe("breadcrumb", () => {
  it("joins the names from the top category down to the node", () => {
    expect(breadcrumb(flat, 4)).toEqual(["마케팅", "브랜드", "사례"]);
    expect(breadcrumb(flat, 2)).toEqual(["마케팅"]);
  });

  it("returns an empty path for an unknown id", () => {
    expect(breadcrumb(flat, 999)).toEqual([]);
  });
});

describe("visibleNodes", () => {
  it("lists only roots when nothing is expanded and descends into expanded nodes", () => {
    const roots = buildTree(flat);
    expect(visibleNodes(roots, new Set()).map((n) => n.category.id)).toEqual([2, 6, 1]);
    expect(visibleNodes(roots, new Set([2, 3])).map((n) => n.category.id)).toEqual([2, 3, 4, 6, 1]);
  });
});
