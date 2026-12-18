import { type FormEvent, useState } from "react";

import { LanguageSelect } from "../components/Layout";
import { Button } from "../components/ui/button";
import { Card } from "../components/ui/card";
import { ErrorText, Field, Input } from "../components/ui/field";
import { rich, t, useLocale } from "../i18n";
import { clearToken, setToken } from "../lib/token";

export function LoginPage() {
  useLocale();
  const [token, setValue] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setToken(token);
    const response = await fetch("/v1/system", { headers: { Authorization: `Bearer ${token.trim()}` } });
    setBusy(false);
    if (response.ok) {
      window.location.hash = "#/system";
      window.location.reload();
      return;
    }
    clearToken();
    setError(
      response.status === 401
        ? t("common.login.invalid")
        : t("common.login.httpError", { status: String(response.status) }),
    );
  }

  return (
    <main className="mx-auto mt-24 max-w-md px-4">
      <div className="mb-2 flex items-center justify-between">
        <p className="font-mono text-sm text-emerald-400">secforge/ai</p>
        <LanguageSelect />
      </div>
      <h1 className="mb-1 text-xl font-semibold text-zinc-50">{t("common.login.title")}</h1>
      <p className="mb-5 text-sm text-zinc-400">
        {rich("common.login.intro", {
          serve: <code className="font-mono text-zinc-200">secforge-ai serve</code>,
          rotate: <code className="font-mono text-zinc-200">secforge-ai token rotate</code>,
        })}
      </p>
      <Card>
        <form onSubmit={submit} className="space-y-3">
          <Field label={t("common.login.token")}>
            {(id) => (
              <Input
                id={id}
                type="password"
                autoComplete="off"
                required
                value={token}
                onChange={(e) => setValue(e.target.value)}
              />
            )}
          </Field>
          <ErrorText error={error} />
          <Button type="submit" disabled={busy || !token.trim()}>
            {t("common.login.submit")}
          </Button>
        </form>
      </Card>
      <p className="mt-4 text-xs text-zinc-500">
        {t("common.login.responsible")}
      </p>
    </main>
  );
}
