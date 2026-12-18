import { describe, expect, it } from "vitest";

import { formatRate } from "../pages/Metrics";

describe("formatRate", () => {
  it("mostra sempre o denominador", () => {
    expect(formatRate({ numerator: 1, denominator: 4, value: 0.25 })).toBe("1 de 4 (25,0%)");
  });

  it("sem denominador, diz que não há dados", () => {
    expect(formatRate({ numerator: 0, denominator: 0, value: null })).toBe("sem dados (0 de 0)");
  });
});
