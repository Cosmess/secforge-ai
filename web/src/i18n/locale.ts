// Idioma da interface (ADR-0040). Estado global simples: `t()` lê o idioma atual em qualquer
// lugar, e a raiz da aplicação assina as mudanças para re-renderizar a árvore inteira.
import { useSyncExternalStore } from "react";

export const LOCALES = ["pt-BR", "en", "zh-CN", "ru"] as const;
export type Locale = (typeof LOCALES)[number];

/** Nome de cada idioma no próprio idioma, para o seletor. */
export const LOCALE_NAMES: Record<Locale, string> = {
  "pt-BR": "Português (Brasil)",
  en: "English",
  "zh-CN": "简体中文",
  ru: "Русский",
};

export const DEFAULT_LOCALE: Locale = "pt-BR";
const STORAGE_KEY = "secforge.locale";

let current: Locale = DEFAULT_LOCALE;
const listeners = new Set<() => void>();

export function isLocale(value: unknown): value is Locale {
  return typeof value === "string" && (LOCALES as readonly string[]).includes(value);
}

/** Idioma suportado mais próximo de uma tag BCP 47 (`en-US` → `en`, `zh-Hans-CN` → `zh-CN`). */
export function matchLocale(tag: string): Locale | null {
  const lower = tag.toLowerCase();
  if (lower.startsWith("pt")) return "pt-BR";
  if (lower.startsWith("en")) return "en";
  if (lower.startsWith("zh")) return "zh-CN";
  if (lower.startsWith("ru")) return "ru";
  return null;
}

export function getLocale(): Locale {
  return current;
}

export function setLocale(locale: Locale): void {
  if (locale === current) return;
  current = locale;
  try {
    localStorage.setItem(STORAGE_KEY, locale);
  } catch {
    // armazenamento indisponível: vale só nesta página
  }
  if (typeof document !== "undefined") document.documentElement.lang = locale;
  for (const listener of listeners) listener();
}

/** Escolha inicial: preferência salva, depois o idioma do navegador, depois português. */
export function initLocale(): void {
  let saved: string | null = null;
  try {
    saved = localStorage.getItem(STORAGE_KEY);
  } catch {
    saved = null;
  }
  const preferred = isLocale(saved)
    ? saved
    : (navigator.languages ?? [navigator.language]).map(matchLocale).find((l) => l !== null);
  current = preferred ?? DEFAULT_LOCALE;
  document.documentElement.lang = current;
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** Idioma atual; o componente que chama re-renderiza quando ele muda. */
export function useLocale(): Locale {
  return useSyncExternalStore(subscribe, getLocale, getLocale);
}

/** Só para testes: volta ao idioma padrão sem gravar preferência. */
export function resetLocaleForTests(locale: Locale = DEFAULT_LOCALE): void {
  current = locale;
  for (const listener of listeners) listener();
}
