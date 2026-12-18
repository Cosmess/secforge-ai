import { describe, expect, it } from "vitest";

import { describeLocator } from "../pages/Recorder";

describe("describeLocator", () => {
  it("descreve cada tipo de localizador estruturado", () => {
    expect(describeLocator({ by: "testid", value: "chat-input" })).toBe('test ID "chat-input"');
    expect(describeLocator({ by: "role", value: "button", name: "Perguntar" })).toBe('papel button "Perguntar"');
    expect(describeLocator({ by: "role", value: "textbox" })).toBe("papel textbox");
    expect(describeLocator({ by: "label", value: "Sua pergunta" })).toBe('rótulo "Sua pergunta"');
    expect(describeLocator({ by: "css", value: ".bubble.bot" })).toBe("css .bubble.bot");
  });
});
