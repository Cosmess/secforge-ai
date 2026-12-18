import { isValidElement } from "react";
import { afterEach, describe, expect, it } from "vitest";

import { type MessageKey, rich, t } from "../i18n";
import type { Message } from "../i18n/catalog";
import { LOCALES, getLocale, matchLocale, resetLocaleForTests, setLocale } from "../i18n/locale";
import { admin } from "../i18n/messages/admin";
import { assessment } from "../i18n/messages/assessment";
import { browser } from "../i18n/messages/browser";
import { common } from "../i18n/messages/common";
import { target } from "../i18n/messages/target";

const CATALOGS = { admin, assessment, browser, common, target };

afterEach(() => resetLocaleForTests());

function placeholders(message: Message): string[] {
  const texts = typeof message === "string" ? [message] : Object.values(message);
  const names = new Set<string>();
  for (const text of texts) for (const m of text.matchAll(/\{(\w+)\}/g)) names.add(m[1] as string);
  return [...names].sort();
}

describe("catálogos", () => {
  for (const [area, catalog] of Object.entries(CATALOGS)) {
    const source = catalog["pt-BR"] as Record<string, Message>;
    for (const locale of LOCALES) {
      it(`${area} (${locale}): mesmas chaves e parâmetros do português, sem texto vazio`, () => {
        const messages = catalog[locale] as Record<string, Message>;
        expect(Object.keys(messages).sort()).toEqual(Object.keys(source).sort());
        for (const [key, message] of Object.entries(messages)) {
          const value = source[key] as Message;
          // `count` pode faltar numa forma de plural ("um item"), mas nenhum outro parâmetro
          const expected = placeholders(value).filter((p) => p !== "count");
          const got = placeholders(message).filter((p) => p !== "count");
          expect(got, `${area}.${key} (${locale})`).toEqual(expected);
          const texts = typeof message === "string" ? [message] : Object.values(message);
          for (const text of texts) expect(text.trim(), `${area}.${key} (${locale})`).not.toBe("");
          if (typeof value !== "string") {
            expect(typeof message, `${area}.${key} (${locale}) precisa ser plural`).toBe("object");
          }
        }
      });
    }
  }
});

describe("t e rich", () => {
  it("usa o idioma atual e troca sem recarregar", () => {
    expect(t("common.nav.home")).toBe("Início");
    setLocale("en");
    expect(getLocale()).toBe("en");
    expect(t("common.nav.home")).toBe("Home");
    setLocale("ru");
    expect(t("common.nav.home")).toBe("Главная");
    expect(localStorage.getItem("secforge.locale")).toBe("ru");
    expect(document.documentElement.lang).toBe("ru");
  });

  it("interpola parâmetros e deixa intacto o que não foi passado", () => {
    expect(t("common.login.httpError", { status: "503" })).toBe("Erro 503.");
    expect(t("common.login.httpError")).toBe("Erro {status}.");
  });

  it("rich insere elementos React no lugar dos marcadores", () => {
    const node = rich("common.login.intro", { serve: "<S>", rotate: "<R>" });
    expect(isValidElement(node)).toBe(true);
    const children = (node as { props: { children: unknown[] } }).props.children;
    expect(children).toContain("<S>");
    expect(children).toContain("<R>");
  });

  it("chave sem tradução cai no português e, por fim, na própria chave", () => {
    expect(t("common.nav.home" as MessageKey)).toBe("Início");
    expect(t("common.nao.existe" as MessageKey)).toBe("common.nao.existe");
  });
});

describe("escolha do idioma", () => {
  it("aproxima tags BCP 47 dos idiomas suportados", () => {
    expect(matchLocale("en-US")).toBe("en");
    expect(matchLocale("zh-Hans-CN")).toBe("zh-CN");
    expect(matchLocale("ru-RU")).toBe("ru");
    expect(matchLocale("pt-PT")).toBe("pt-BR");
    expect(matchLocale("de-DE")).toBeNull();
  });
});
