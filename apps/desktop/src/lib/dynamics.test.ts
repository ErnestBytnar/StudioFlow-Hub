import { describe, expect, it } from "vitest";
import { stillGaps } from "./dynamics";

describe("still gaps", () => {
  it("finds stretches without a picture change", () => {
    const d = stillGaps(
      20000,
      [6000],
      [
        { start_ms: 1000, end_ms: 3000, approved: true },
        { start_ms: 13000, end_ms: 14000, approved: false }, // a proposal does not count
        { start_ms: 0, end_ms: 19850, approved: true, template: "progress_bar" },
      ],
      [{ start_ms: 16000, end_ms: 17500 }],
      3000,
    );
    expect(d.gaps).toEqual([{ start_ms: 6000, end_ms: 16000 }]);
    expect([d.changes, d.everyMs]).toEqual([5, 3333]);
  });

  it("does not count a moving list as still", () => {
    const d = stillGaps(20000, [], [{ start_ms: 2000, end_ms: 15000, template: "ranking" }], [], 3000);
    expect(d.gaps).toEqual([{ start_ms: 15000, end_ms: 20000 }]);
  });
});
