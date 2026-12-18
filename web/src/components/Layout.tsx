import type { ReactNode } from "react";

import { href } from "../lib/router";
import { clearToken } from "../lib/token";

export function Layout({ children }: { children: ReactNode }) {
  return (
    <div className="min-h-screen">
      <header className="border-b border-zinc-800 bg-zinc-950/80">
        <nav
          aria-label="Principal"
          className="mx-auto flex max-w-6xl items-center gap-5 px-4 py-2.5 text-sm"
        >
          <a href={href()} className="font-mono font-semibold tracking-tight text-emerald-400">
            secforge<span className="text-zinc-500">/ai</span>
          </a>
          <a href={href()} className="text-zinc-300 hover:text-zinc-100">
            Início
          </a>
          <a href={href("reports")} className="text-zinc-300 hover:text-zinc-100">
            Relatórios
          </a>
          <a href={href("catalog")} className="text-zinc-300 hover:text-zinc-100">
            Catálogo
          </a>
          <a href={href("secrets")} className="text-zinc-300 hover:text-zinc-100">
            Segredos
          </a>
          <a href={href("capabilities")} className="text-zinc-300 hover:text-zinc-100">
            Capacidades
          </a>
          <a href={href("metrics")} className="text-zinc-300 hover:text-zinc-100">
            Métricas
          </a>
          <a href={href("audit")} className="text-zinc-300 hover:text-zinc-100">
            Auditoria
          </a>
          <a href={href("system")} className="text-zinc-300 hover:text-zinc-100">
            Sistema
          </a>
          <a href={href("settings")} className="text-zinc-300 hover:text-zinc-100">
            Configurações
          </a>
          <span className="ml-auto font-mono text-xs text-zinc-500">127.0.0.1 · local</span>
          <button
            type="button"
            className="text-xs text-zinc-400 hover:text-zinc-100"
            onClick={() => {
              clearToken();
              window.location.hash = "#/login";
            }}
          >
            Sair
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
