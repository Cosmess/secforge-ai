import { useEffect, useState } from "react";

// Roteamento por hash: a API só serve arquivos estáticos e não precisa conhecer as rotas da UI.
export type Route =
  | { name: "login" }
  | { name: "home" }
  | { name: "project"; id: string }
  | { name: "target"; id: string }
  | { name: "new-assessment"; targetId: string }
  | { name: "recorder"; targetId: string }
  | { name: "browser-login"; targetId: string }
  | { name: "assessment"; id: string }
  | { name: "finding"; id: string }
  | { name: "audit" }
  | { name: "metrics" }
  | { name: "system" }
  | { name: "secrets" }
  | { name: "capabilities" }
  | { name: "catalog" }
  | { name: "reports" }
  | { name: "settings" }
  | { name: "not-found" };

export function parseRoute(hash: string): Route {
  const parts = hash.replace(/^#\/?/, "").split("/").filter(Boolean).map(decodeURIComponent);
  const [head, id, tail] = parts;
  if (!head) return { name: "home" };
  if (head === "login" && !id) return { name: "login" };
  if (head === "audit" && !id) return { name: "audit" };
  if (head === "metrics" && !id) return { name: "metrics" };
  if (head === "system" && !id) return { name: "system" };
  if (head === "secrets" && !id) return { name: "secrets" };
  if (head === "capabilities" && !id) return { name: "capabilities" };
  if (head === "catalog" && !id) return { name: "catalog" };
  if (head === "reports" && !id) return { name: "reports" };
  if (head === "settings" && !id) return { name: "settings" };
  if (head === "projects" && id && !tail) return { name: "project", id };
  if (head === "targets" && id && tail === "new") return { name: "new-assessment", targetId: id };
  if (head === "targets" && id && tail === "recorder") return { name: "recorder", targetId: id };
  if (head === "targets" && id && tail === "login") return { name: "browser-login", targetId: id };
  if (head === "targets" && id && !tail) return { name: "target", id };
  if (head === "assessments" && id && !tail) return { name: "assessment", id };
  if (head === "findings" && id && !tail) return { name: "finding", id };
  return { name: "not-found" };
}

export function href(...segments: string[]): string {
  return `#/${segments.map(encodeURIComponent).join("/")}`;
}

export function navigate(...segments: string[]): void {
  window.location.hash = href(...segments);
}

export function useRoute(): Route {
  const [route, setRoute] = useState(() => parseRoute(window.location.hash));
  useEffect(() => {
    const onChange = () => setRoute(parseRoute(window.location.hash));
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return route;
}
