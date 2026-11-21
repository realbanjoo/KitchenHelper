import { describe, expect, it } from "vitest";
import { findMissingKeys } from "./parity";

describe("findMissingKeys", () => {
  it("reports nothing when the catalogs match", () => {
    expect(
      findMissingKeys({
        fr: { a: "x", b: { c: "y" } },
        en: { a: "x", b: { c: "y" } },
      }),
    ).toEqual([]);
  });

  it("reports a key present only in fr", () => {
    expect(
      findMissingKeys({ fr: { a: "x", onlyFr: "y" }, en: { a: "x" } }),
    ).toEqual([{ key: "onlyFr", missingFrom: "en" }]);
  });

  it("reports a nested key present only in en", () => {
    expect(
      findMissingKeys({
        fr: { page: { title: "x" } },
        en: { page: { title: "x", subtitle: "y" } },
      }),
    ).toEqual([{ key: "page.subtitle", missingFrom: "fr" }]);
  });
});
