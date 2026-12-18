import { href, parseRoute } from "../lib/router";

describe("parseRoute", () => {
  it.each([
    ["", { name: "home" }],
    ["#/", { name: "home" }],
    ["#/login", { name: "login" }],
    ["#/secrets", { name: "secrets" }],
    ["#/capabilities", { name: "capabilities" }],
    ["#/catalog", { name: "catalog" }],
    ["#/reports", { name: "reports" }],
    ["#/settings", { name: "settings" }],
    ["#/reports/x", { name: "not-found" }],
    ["#/secrets/x", { name: "not-found" }],
    ["#/projects/p1", { name: "project", id: "p1" }],
    ["#/targets/lab-chat", { name: "target", id: "lab-chat" }],
    ["#/targets/lab-chat/new", { name: "new-assessment", targetId: "lab-chat" }],
    ["#/targets/lab-chat/recorder", { name: "recorder", targetId: "lab-chat" }],
    ["#/targets/web/login", { name: "browser-login", targetId: "web" }],
    ["#/metrics", { name: "metrics" }],
    ["#/assessments/lab-1", { name: "assessment", id: "lab-1" }],
    ["#/findings/f%3A1", { name: "finding", id: "f:1" }],
    ["#/targets/x/delete", { name: "not-found" }],
  ])("%s", (hash, route) => {
    expect(parseRoute(hash)).toEqual(route);
  });

  it("codifica segmentos", () => {
    expect(href("findings", "a/b")).toBe("#/findings/a%2Fb");
  });
});
