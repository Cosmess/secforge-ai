// Tradução da interface (ADR-0040): catálogos por área, `t()` para texto e `rich()` para texto
// com elementos no meio. Sem biblioteca externa e sem HTML vindo de tradução (CSP, ADR-0022).
import { type ReactNode, createElement, Fragment } from "react";

import type { Message } from "./catalog";
import { type Locale, getLocale } from "./locale";
import { admin } from "./messages/admin";
import { assessment } from "./messages/assessment";
import { browser } from "./messages/browser";
import { common } from "./messages/common";
import { target } from "./messages/target";

export { LOCALE_NAMES, LOCALES, type Locale, getLocale, initLocale, setLocale, useLocale } from "./locale";

const catalogs = { admin, assessment, browser, common, target };
type Catalogs = typeof catalogs;

export type MessageKey = {
  [N in keyof Catalogs & string]: `${N}.${keyof Catalogs[N]["pt-BR"] & string}`;
}[keyof Catalogs & string];

export type Params = Record<string, string | number>;

function lookup(key: MessageKey, locale: Locale): Message {
  const dot = key.indexOf(".");
  const area = catalogs[key.slice(0, dot) as keyof Catalogs] as Record<Locale, Record<string, Message>>;
  const name = key.slice(dot + 1);
  return area[locale][name] ?? area["pt-BR"][name] ?? key;
}

function choose(message: Message, locale: Locale, params?: Params): string {
  if (typeof message === "string") return message;
  const count = params?.count;
  if (typeof count !== "number") return message.other;
  const rule = new Intl.PluralRules(locale).select(count);
  return message[rule] ?? message.other;
}

const PLACEHOLDER = /\{(\w+)\}/g;

/** Texto traduzido no idioma atual. `{nome}` é trocado por `params.nome`. */
export function t(key: MessageKey, params?: Params): string {
  const locale = getLocale();
  const text = choose(lookup(key, locale), locale, params);
  if (!params) return text;
  return text.replace(PLACEHOLDER, (whole, name: string) =>
    name in params ? formatValue(params[name] as string | number, locale) : whole,
  );
}

/** Como `t`, mas `{nome}` pode ser um elemento React (um `<code>`, um link). */
export function rich(key: MessageKey, nodes: Record<string, ReactNode>, params?: Params): ReactNode {
  const locale = getLocale();
  const text = choose(lookup(key, locale), locale, params);
  const parts: ReactNode[] = [];
  let last = 0;
  for (const match of text.matchAll(PLACEHOLDER)) {
    const name = match[1] as string;
    parts.push(text.slice(last, match.index));
    if (name in nodes) parts.push(nodes[name]);
    else if (params && name in params) parts.push(formatValue(params[name] as string | number, locale));
    else parts.push(match[0]);
    last = (match.index ?? 0) + match[0].length;
  }
  parts.push(text.slice(last));
  return createElement(Fragment, null, ...parts);
}

function formatValue(value: string | number, locale: Locale): string {
  return typeof value === "number" ? value.toLocaleString(locale) : value;
}

/** Data e hora no idioma atual. */
export function formatDateTime(value: string | Date): string {
  return new Date(value).toLocaleString(getLocale(), { dateStyle: "short", timeStyle: "medium" });
}

/** Número no idioma atual. */
export function formatNumber(value: number, options?: Intl.NumberFormatOptions): string {
  return value.toLocaleString(getLocale(), options);
}
