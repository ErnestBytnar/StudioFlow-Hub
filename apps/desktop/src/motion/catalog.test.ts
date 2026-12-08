import { describe, expect, it } from "vitest";
import fixture from "../../../../core/tests/fixtures/motion-catalog.json";
import { buildCatalog } from "./catalog";

describe("template catalog for the assistant", () => {
  it("matches the core's test fixture (copy dist/motion-catalog.json there after a template change)", () => {
    expect(JSON.parse(JSON.stringify(buildCatalog()))).toEqual(fixture);
  });
});
