import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { api, call } from "../api/client";
import { PageTitle } from "../components/Layout";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Card, CardHeader } from "../components/ui/card";
import { ErrorText, Field, Input } from "../components/ui/field";
import { formatDate } from "../lib/format";
import { href } from "../lib/router";

// O valor é só de escrita (ADR-0019): nenhuma resposta da API o devolve, e a tela o descarta
// assim que o envio termina, com sucesso ou erro.
export function SecretsPage() {
  const queryClient = useQueryClient();
  const secrets = useQuery({ queryKey: ["secrets"], queryFn: () => call(api.GET("/v1/secrets")) });
  const [ref, setRef] = useState("");
  const [description, setDescription] = useState("");
  const [value, setValue] = useState("");
  const [confirming, setConfirming] = useState<string | null>(null);

  const refresh = () => queryClient.invalidateQueries({ queryKey: ["secrets"] });
  const save = useMutation({
    mutationFn: (body: { ref: string; value: string; description: string }) =>
      call(
        api.PUT("/v1/secrets/{ref}", {
          params: { path: { ref: body.ref } },
          body: { value: body.value, description: body.description },
        }),
      ),
    onSettled: () => setValue(""),
    onSuccess: async () => {
      setRef("");
      setDescription("");
      await refresh();
    },
  });
  const remove = useMutation({
    mutationFn: (target: string) =>
      call(api.DELETE("/v1/secrets/{ref}", { params: { path: { ref: target } } })),
    onSettled: () => setConfirming(null),
    onSuccess: refresh,
  });

  const existing = secrets.data?.find((s) => s.ref === ref.trim());

  function submit(event: FormEvent) {
    event.preventDefault();
    save.mutate({ ref: ref.trim(), value, description: description.trim() });
  }

  return (
    <>
      <PageTitle
        kicker="Cifrados com AES-256-GCM; o valor nunca volta para a tela"
        title="Segredos"
      />
      <Card>
        <CardHeader
          title="Cadastrar ou trocar valor"
          description="Credenciais de alvos e canaries plantados. Referencie pelo nome no cadastro do alvo."
        />
        <form onSubmit={submit} className="grid gap-3 md:grid-cols-3" autoComplete="off">
          <Field label="Nome" hint="Letras, números, ponto, hífen, sublinhado e dois-pontos.">
            {(fid) => (
              <Input
                id={fid}
                required
                maxLength={128}
                pattern="[A-Za-z0-9][A-Za-z0-9._:\-]*"
                value={ref}
                onChange={(e) => setRef(e.target.value)}
              />
            )}
          </Field>
          <Field label="Descrição (opcional)">
            {(fid) => (
              <Input id={fid} maxLength={500} value={description} onChange={(e) => setDescription(e.target.value)} />
            )}
          </Field>
          <Field label="Valor" hint={existing ? "Já existe: o valor atual será substituído." : "Não é exibido depois."}>
            {(fid) => (
              <Input
                id={fid}
                type="password"
                required
                autoComplete="new-password"
                spellCheck={false}
                value={value}
                onChange={(e) => setValue(e.target.value)}
              />
            )}
          </Field>
          <div className="md:col-span-3">
            <ErrorText error={save.error} />
            <Button type="submit" className="mt-2" disabled={save.isPending}>
              {existing ? "Trocar valor" : "Cadastrar segredo"}
            </Button>
          </div>
        </form>
      </Card>
      <Card>
        <CardHeader
          title="Cadastrados"
          description="Um segredo em uso por algum alvo não pode ser apagado; troque o valor se precisar."
        />
        <ErrorText error={secrets.error ?? remove.error} />
        {secrets.data && secrets.data.length === 0 ? (
          <p className="text-sm text-zinc-400">Nenhum segredo cadastrado.</p>
        ) : null}
        <ul className="divide-y divide-zinc-800 text-sm" data-testid="secrets">
          {secrets.data?.map((s) => (
            <li key={s.ref} className="flex flex-wrap items-center gap-3 py-2">
              <span className="font-mono text-zinc-100">{s.ref}</span>
              <span className="text-zinc-400">{s.description}</span>
              <span className="text-xs text-zinc-500">atualizado {formatDate(s.updated_at)}</span>
              <span className="ml-auto flex flex-wrap items-center gap-2">
                {(s.used_by ?? []).length > 0 ? (
                  (s.used_by ?? []).map((t) => (
                    <a key={t} href={href("targets", t)}>
                      <Badge tone="neutral">{t}</Badge>
                    </a>
                  ))
                ) : (
                  <Badge tone="warn">sem uso</Badge>
                )}
                <Button variant="ghost" onClick={() => setRef(s.ref)}>
                  Trocar valor
                </Button>
                {confirming === s.ref ? (
                  <Button variant="danger" disabled={remove.isPending} onClick={() => remove.mutate(s.ref)}>
                    Confirmar exclusão
                  </Button>
                ) : (
                  <Button
                    variant="secondary"
                    disabled={(s.used_by ?? []).length > 0}
                    title={(s.used_by ?? []).length > 0 ? "Em uso por alvos" : undefined}
                    onClick={() => setConfirming(s.ref)}
                  >
                    Apagar
                  </Button>
                )}
              </span>
            </li>
          ))}
        </ul>
      </Card>
    </>
  );
}
