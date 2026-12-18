import { describe, expect, it } from "vitest";

import type { Schemas } from "../api/client";
import { judgeSummary, unverifiedNotice } from "../components/Judge";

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

describe("unverifiedNotice", () => {
  it("só avisa quando há número fora dos dados", () => {
    expect(unverifiedNotice([])).toBeNull();
    expect(unverifiedNotice(["17"])).toBe("Confira: 17 não aparece nos dados do relatório.");
    expect(unverifiedNotice(["17", "40"])).toBe("Confira: 17, 40 não aparecem nos dados do relatório.");
  });
});
