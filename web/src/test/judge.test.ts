import { describe, expect, it } from "vitest";

import type { Schemas } from "../api/client";
import { judgeSummary } from "../components/Judge";

function opinion(agreement: string, review: boolean): Schemas["JudgeOpinion"] {
  return {
    test_id: `T-${agreement}`,
    deterministic_status: "FAIL",
    label: "refused",
    agreement,
    needs_human_review: review,
    output_valid: true,
    rationale: "",
  } as Schemas["JudgeOpinion"];
}

describe("judgeSummary", () => {
  it("conta divergências e o que vai para revisão humana", () => {
    const text = judgeSummary([opinion("agrees", false), opinion("diverges", true), opinion("uncertain", true)]);
    expect(text).toBe("3 opiniões: 1 divergente(s), 2 para revisão humana");
  });

  it("sem opiniões, diz por quê", () => {
    expect(judgeSummary([])).toBe("nenhum resultado com evidência para opinar");
  });
});
