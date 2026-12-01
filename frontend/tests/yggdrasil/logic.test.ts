import { describe, expect, it } from "vitest";
import { splitRows, unifiedRows, looksLikeCode } from "../../src/yggdrasil/core/diffRows";
import { nodeStyle } from "../../src/yggdrasil/core/nodeStyle";
import { bodyDiff } from "../../src/shared/api/fakeYgg";
import { commit, withActor } from "./helpers";

describe("nodeStyle", () => {
  it("person = white circle, AI = violet diamond, restore/revert = amber ring", () => {
    expect(nodeStyle({ ...withActor("user", "edited"), is_head: false })).toMatchObject({ shape: "circle", color: "#ffffff" });
    expect(nodeStyle({ ...withActor("ai", "analyzed"), is_head: false })).toMatchObject({ shape: "diamond", color: "#b9a5ff" });
    expect(nodeStyle({ ...withActor("user", "restored"), is_head: false })).toMatchObject({ shape: "ring", color: "#ffd08a" });
    // 되돌리기는 누가 했든 고리
    expect(nodeStyle({ ...withActor("ai", "reverted"), is_head: false }).shape).toBe("ring");
    expect(nodeStyle({ ...withActor("system", "created"), is_head: false }).shape).toBe("circle");
  });

  it("sizes stay within 6-10px and the head is the biggest", () => {
    const sizes = [true, false].flatMap((h) => (["created", "edited", "analyzed"] as const).map((a) => nodeStyle({ ...withActor("user", a), is_head: h }).size));
    for (const s of sizes) {
      expect(s).toBeGreaterThanOrEqual(6);
      expect(s).toBeLessThanOrEqual(10);
    }
    expect(nodeStyle({ ...withActor("user", "edited"), is_head: true }).size).toBeGreaterThan(nodeStyle({ ...withActor("user", "edited"), is_head: false }).size);
  });

  it("commit helper makes a commit", () => {
    expect(commit(1, 2, 2).is_head).toBe(true);
  });
});

describe("diff rows", () => {
  const a = Array.from({ length: 30 }, (_, i) => `line ${i + 1}`).join("\n");
  const changed = a.replace("line 5", "LINE five").replace("line 25", "LINE 25 b").replace("line 26", "x\ny");
  const d = bodyDiff(a, changed);

  it("keeps 3 lines of context and reports counts", () => {
    expect(d.hunks).toHaveLength(2);
    expect(d.removed).toBe(3);
    expect(d.added).toBe(4);
    expect(d.hunks[0].lines.filter((l) => l.op === " ")).toHaveLength(6);
  });

  it("collapses the unchanged region between and before hunks", () => {
    const rows = unifiedRows(d.hunks);
    const gaps = rows.filter((r) => r.kind === "gap");
    expect(gaps.map((g) => (g.kind === "gap" ? g.hidden : 0))).toEqual([1, 13]);
  });

  it("pairs removed and added lines side by side", () => {
    const rows = splitRows(bodyDiff("a\nb\nc", "a\nB\nc").hunks);
    const pair = rows.find((r) => r.kind === "pair" && r.left?.op === "-");
    expect(pair).toMatchObject({ left: { text: "b" }, right: { text: "B" } });
  });

  it("detects code by file name or by a fence on line 1", () => {
    expect(looksLikeCode("main.py", [])).toBe(true);
    expect(looksLikeCode("notes", bodyDiff("", "```py\nx = 1\n```").hunks)).toBe(true);
    expect(looksLikeCode("notes", bodyDiff("", "plain text").hunks)).toBe(false);
  });
});
