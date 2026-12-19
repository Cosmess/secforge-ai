import type { ReactNode } from "react";

import { LOCALE_NAMES, LOCALES, type Locale, setLocale, t, useLocale } from "../i18n";
import { href } from "../lib/router";
import { clearToken } from "../lib/token";

/** Seletor de idioma da interface; a escolha fica no navegador (ADR-0040). */
export function LanguageSelect() {
  const locale = useLocale();
  return (
    <label className="flex items-center gap-1.5 text-xs text-zinc-500">
      <span className="sr-only">{t("common.nav.language")}</span>
      <select
        aria-label={t("common.nav.language")}
        className="rounded border border-zinc-800 bg-zinc-950 px-1.5 py-0.5 text-xs text-zinc-300"
        value={locale}
        onChange={(e) => setLocale(e.target.value as Locale)}
      >
        {LOCALES.map((l) => (
          <option key={l} value={l} lang={l}>
            {LOCALE_NAMES[l]}
          </option>
        ))}
      </select>
    </label>
  );
}

export function Layout({ children }: { children: ReactNode }) {
  return (
    <div className="min-h-screen">
      <header className="border-b border-zinc-800 bg-zinc-950/80">
        <nav
          aria-label={t("common.nav.label")}
          className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-5 gap-y-1 px-4 py-2.5 text-sm *:whitespace-nowrap"
        >
          <a href={href()} className="font-mono font-semibold tracking-tight text-emerald-400">
            secforge<span className="text-zinc-500">/ai</span>
          </a>
          <a href={href()} className="text-zinc-300 hover:text-zinc-100">
            {t("common.nav.home")}
          </a>
          <a href={href("reports")} className="text-zinc-300 hover:text-zinc-100">
            {t("common.nav.reports")}
          </a>
          <a href={href("catalog")} className="text-zinc-300 hover:text-zinc-100">
            {t("common.nav.catalog")}
          </a>
          <a href={href("secrets")} className="text-zinc-300 hover:text-zinc-100">
            {t("common.nav.secrets")}
          </a>
          <a href={href("capabilities")} className="text-zinc-300 hover:text-zinc-100">
            {t("common.nav.capabilities")}
          </a>
          <a href={href("metrics")} className="text-zinc-300 hover:text-zinc-100">
            {t("common.nav.metrics")}
          </a>
          <a href={href("audit")} className="text-zinc-300 hover:text-zinc-100">
            {t("common.nav.audit")}
          </a>
          <a href={href("system")} className="text-zinc-300 hover:text-zinc-100">
            {t("common.nav.system")}
          </a>
          <a href={href("settings")} className="text-zinc-300 hover:text-zinc-100">
            {t("common.nav.settings")}
          </a>
          <span className="ml-auto font-mono text-xs text-zinc-500">{t("common.nav.local")}</span>
          <LanguageSelect />
          <button
            type="button"
            className="text-xs text-zinc-400 hover:text-zinc-100"
            onClick={() => {
              clearToken();
              window.location.hash = "#/login";
            }}
          >
            {t("common.nav.logout")}
          </button>
        </nav>
      </header>
      <main className="mx-auto max-w-6xl space-y-4 px-4 py-6">{children}</main>
    </div>
  );
}

export function PageTitle({ kicker, title, aside }: { kicker?: ReactNode; title: ReactNode; aside?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3">
      <div>
        {kicker ? <div className="mb-1 text-xs text-zinc-500">{kicker}</div> : null}
        <h1 className="text-xl font-semibold text-zinc-50">{title}</h1>
      </div>
      {aside}
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="rounded border border-dashed border-zinc-800 p-4 text-sm text-zinc-500">{children}</p>;
}
