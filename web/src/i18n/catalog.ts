import type { Locale } from "./locale";

/** Formas de plural do Unicode CLDR; `other` é obrigatória. O russo usa `one`, `few` e `many`. */
export type Plural = Partial<Record<Intl.LDMLPluralRule, string>> & { other: string };
export type Message = string | Plural;

type Translations<K extends string> = Record<Exclude<Locale, "pt-BR">, Record<K, Message>>;

/**
 * Catálogo de uma área da interface. O português é a fonte; o compilador exige que cada idioma
 * tenha exatamente as mesmas chaves (uma chave a mais ou a menos não compila).
 */
export function defineMessages<const T extends Record<string, Message>>(
  source: T,
  translations: Translations<keyof T & string>,
): Record<Locale, Record<keyof T & string, Message>> {
  return { "pt-BR": source, ...translations };
}
