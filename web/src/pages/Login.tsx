import { type FormEvent, useState } from "react";

import { Button } from "../components/ui/button";
import { Card } from "../components/ui/card";
import { ErrorText, Field, Input } from "../components/ui/field";
import { clearToken, setToken } from "../lib/token";

export function LoginPage() {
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
    setError(response.status === 401 ? "Token inválido ou revogado." : `Erro ${response.status}.`);
  }

  return (
    <main className="mx-auto mt-24 max-w-md px-4">
      <p className="mb-2 font-mono text-sm text-emerald-400">secforge/ai</p>
      <h1 className="mb-1 text-xl font-semibold text-zinc-50">Primeiro acesso</h1>
      <p className="mb-5 text-sm text-zinc-400">
        Na primeira vez, o comando <code className="font-mono text-zinc-200">secforge-ai serve</code> mostra o
        token no terminal. Ele fica guardado só nesta aba e some quando você a fecha. Perdeu o token? Rode{" "}
        <code className="font-mono text-zinc-200">secforge-ai token rotate</code>.
      </p>
      <Card>
        <form onSubmit={submit} className="space-y-3">
          <Field label="Token da API">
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
            Entrar
          </Button>
        </form>
      </Card>
      <p className="mt-4 text-xs text-zinc-500">
        Use apenas em sistemas que você possui ou tem autorização por escrito para testar.
      </p>
    </main>
  );
}
