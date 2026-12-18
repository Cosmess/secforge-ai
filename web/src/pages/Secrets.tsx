import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { api, call } from "../api/client";
import { PageTitle } from "../components/Layout";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Card, CardHeader } from "../components/ui/card";
import { ErrorText, Field, Input } from "../components/ui/field";
import { t } from "../i18n";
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
        kicker={t("admin.secrets.kicker")}
        title={t("admin.secrets.title")}
      />
      <Card>
        <CardHeader
          title={t("admin.secrets.form.title")}
          description={t("admin.secrets.form.description")}
        />
        <form onSubmit={submit} className="grid gap-3 md:grid-cols-3" autoComplete="off">
          <Field label={t("admin.secrets.form.name")} hint={t("admin.secrets.form.nameHint")}>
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
          <Field label={t("admin.secrets.form.description_")}>
            {(fid) => (
              <Input id={fid} maxLength={500} value={description} onChange={(e) => setDescription(e.target.value)} />
            )}
          </Field>
          <Field
            label={t("admin.secrets.form.value")}
            hint={existing ? t("admin.secrets.form.valueHintExisting") : t("admin.secrets.form.valueHintNew")}
          >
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
              {existing ? t("admin.secrets.form.replace") : t("admin.secrets.form.create")}
            </Button>
          </div>
        </form>
      </Card>
      <Card>
        <CardHeader
          title={t("admin.secrets.list.title")}
          description={t("admin.secrets.list.description")}
        />
        <ErrorText error={secrets.error ?? remove.error} />
        {secrets.data && secrets.data.length === 0 ? (
          <p className="text-sm text-zinc-400">{t("admin.secrets.list.empty")}</p>
        ) : null}
        <ul className="divide-y divide-zinc-800 text-sm" data-testid="secrets">
          {secrets.data?.map((s) => (
            <li key={s.ref} className="flex flex-wrap items-center gap-3 py-2">
              <span className="font-mono text-zinc-100">{s.ref}</span>
              <span className="text-zinc-400">{s.description}</span>
              <span className="text-xs text-zinc-500">{t("admin.secrets.list.updated", { date: formatDate(s.updated_at) })}</span>
              <span className="ml-auto flex flex-wrap items-center gap-2">
                {(s.used_by ?? []).length > 0 ? (
                  (s.used_by ?? []).map((targetId) => (
                    <a key={targetId} href={href("targets", targetId)}>
                      <Badge tone="neutral">{targetId}</Badge>
                    </a>
                  ))
                ) : (
                  <Badge tone="warn">{t("admin.secrets.list.unused")}</Badge>
                )}
                <Button variant="ghost" onClick={() => setRef(s.ref)}>
                  {t("admin.secrets.list.replace")}
                </Button>
                {confirming === s.ref ? (
                  <Button variant="danger" disabled={remove.isPending} onClick={() => remove.mutate(s.ref)}>
                    {t("admin.secrets.list.confirmDelete")}
                  </Button>
                ) : (
                  <Button
                    variant="secondary"
                    disabled={(s.used_by ?? []).length > 0}
                    title={(s.used_by ?? []).length > 0 ? t("admin.secrets.list.inUse") : undefined}
                    onClick={() => setConfirming(s.ref)}
                  >
                    {t("admin.secrets.list.delete")}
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
