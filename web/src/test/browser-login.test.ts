import { describe, expect, it } from "vitest";

import { LOGIN_KEYS, pagePoint } from "../pages/BrowserLogin";

const PAGE = { width: 1280, height: 800 };

describe("pagePoint", () => {
  it("converte o clique na imagem reduzida para pixels da página", () => {
    expect(pagePoint(320, 200, { width: 640, height: 400 }, PAGE)).toEqual({ x: 640, y: 400 });
  });

  it("nunca sai da área da página", () => {
    expect(pagePoint(-5, 9999, { width: 640, height: 400 }, PAGE)).toEqual({ x: 0, y: 799 });
    expect(pagePoint(640, 400, { width: 640, height: 400 }, PAGE)).toEqual({ x: 1279, y: 799 });
  });
});

describe("LOGIN_KEYS", () => {
  it("oferece só teclas de digitação e navegação", () => {
    expect(LOGIN_KEYS).not.toContain("Control");
    expect(LOGIN_KEYS).toContain("Enter");
  });
});
