import { describe, expect, it } from "vitest";
import { parseGalaxyParams, withQueryParam } from "../../src/galaxy/core/params";

describe("parseGalaxyParams", () => {
  it("reads demo and q", () => {
    expect(parseGalaxyParams("?demo=1000&q=브랜드")).toEqual({ demo: 1000, q: "브랜드" });
  });
  it("defaults to no demo and an empty query", () => {
    expect(parseGalaxyParams("")).toEqual({ demo: null, q: "" });
  });
  it("ignores invalid demo values and clamps big ones", () => {
    expect(parseGalaxyParams("?demo=abc").demo).toBeNull();
    expect(parseGalaxyParams("?demo=0").demo).toBeNull();
    expect(parseGalaxyParams("?demo=-5").demo).toBeNull();
    expect(parseGalaxyParams("?demo=99999999").demo).toBe(20000);
  });
  it("trims the query", () => {
    expect(parseGalaxyParams("?q=%20abc%20").q).toBe("abc");
  });
});

describe("withQueryParam", () => {
  it("sets q and keeps other parameters", () => {
    expect(withQueryParam("?demo=1000", "별")).toBe("?demo=1000&q=%EB%B3%84");
  });
  it("removes q when empty and returns an empty string if nothing is left", () => {
    expect(withQueryParam("?q=a&demo=5", "")).toBe("?demo=5");
    expect(withQueryParam("?q=a", "")).toBe("");
  });
});
