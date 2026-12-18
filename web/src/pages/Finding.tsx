import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { api, call, fetchText, type Schemas } from "../api/client";
import { FindingStateBadge, SeverityBadge, findingLabel } from "../components/labels";
import { PageTitle } from "../components/Layout";
import { Button } from "../components/ui/button";
import { Card, CardHeader } from "../components/ui/card";
import { ErrorText, Field, Input, Select, Textarea } from "../components/ui/field";
import { t } from "../i18n";
import { formatDate, localInputToIso } from "../lib/format";

export function FindingPage({ id }: { id: string }) {
  const finding = useQuery({
    queryKey: ["finding", id],
    queryFn: () => call(api.GET("/v1/findings/{finding_id}", { params: { path: { finding_id: id } } })),
  });
  const f = finding.data;
  return (
    <>
      <PageTitle
        kicker={t("assessment.finding.kicker")}
        title={f?.title ?? id}
        aside={
          f ? (
            <div className="flex gap-2">
              <FindingStateBadge state={f.state} />
              <SeverityBadge severity={f.severity} />
            </div>
          ) : null
        }
      />
      <ErrorText error={finding.error} />
      {f ? (
        <>
          <Card>
            <CardHeader
              title={t("assessment.finding.description")}
              description={t("assessment.finding.meta", {
                framework: f.category.framework,
                edition: f.category.edition,
                category: f.category.category,
                confidence: f.confidence,
                channel: f.channel,
              })}
            />
            <p className="text-sm whitespace-pre-wrap text-zinc-300">{f.description}</p>
            {f.mitigation ? (
              <>
                <h3 className="mt-4 mb-1 text-xs font-semibold uppercase text-zinc-400">{t("assessment.finding.mitigation")}</h3>
                <p className="text-sm whitespace-pre-wrap text-zinc-300">{f.mitigation}</p>
              </>
            ) : null}
            {f.reproduction ? (
              <>
                <h3 className="mt-4 mb-1 text-xs font-semibold uppercase text-zinc-400">{t("assessment.finding.reproduction")}</h3>
                <p className="text-sm whitespace-pre-wrap text-zinc-300">{f.reproduction}</p>
              </>
            ) : null}
          </Card>
          {(f.evidence_refs ?? []).map((ref) => (
            <Evidence key={ref} id={ref} />
          ))}
          <Triage finding={f} />
          <History id={id} />
        </>
      ) : null}
    </>
  );
}

/** Evidência sanitizada mostrada como texto puro: o conteúdo do alvo nunca vira HTML. */
export function Evidence({ id }: { id: string }) {
  const evidence = useQuery({
    queryKey: ["evidence", id],
    queryFn: () => fetchText(`/v1/evidence/${encodeURIComponent(id)}`),
  });
  return (
    <Card>
      <CardHeader title={t("assessment.evidence.title")} description={<span className="font-mono">{id}</span>} />
      <ErrorText error={evidence.error} />
      <pre
        data-testid="evidence"
        className="max-h-96 overflow-auto rounded border border-zinc-800 bg-zinc-950 p-3 font-mono text-xs whitespace-pre-wrap text-zinc-300"
      >
        {evidence.data ?? t("assessment.evidence.loading")}
      </pre>
    </Card>
  );
}

function Triage({ finding }: { finding: Schemas["Finding"] }) {
  const queryClient = useQueryClient();
  const transitions = useQuery({
    queryKey: ["finding", finding.id, "transitions", finding.state],
    queryFn: () =>
      call(api.GET("/v1/findings/{finding_id}/transitions", { params: { path: { finding_id: finding.id } } })),
  });
  const [to, setTo] = useState("");
  const [justification, setJustification] = useState("");
  const [owner, setOwner] = useState("");
  const [expires, setExpires] = useState("");
  const review = useMutation({
    mutationFn: () =>
      call(
        api.POST("/v1/findings/{finding_id}/reviews", {
          params: { path: { finding_id: finding.id } },
          body: {
            to: to as Schemas["FindingState"],
            justification,
            owner: owner || null,
            risk_expires_at: expires ? localInputToIso(expires) : null,
          },
        }),
      ),
    onSuccess: async () => {
      setJustification("");
      setTo("");
      await queryClient.invalidateQueries({ queryKey: ["finding", finding.id] });
    },
  });
  const options = transitions.data ?? [];
  const accepting = to === "accepted_risk";

  function submit(event: FormEvent) {
    event.preventDefault();
    review.mutate();
  }

  return (
    <Card>
      <CardHeader title={t("assessment.triage.title")} description={t("assessment.triage.description")} />
      {options.length === 0 ? (
        <p className="text-sm text-zinc-500">{t("assessment.triage.none")}</p>
      ) : (
        <form onSubmit={submit} className="grid gap-3 md:grid-cols-2">
          <Field label={t("assessment.triage.newState")}>
            {(fid) => (
              <Select id={fid} required value={to} onChange={(e) => setTo(e.target.value)}>
                <option value="" disabled>
                  {t("assessment.triage.choose")}
                </option>
                {options.map((s) => (
                  <option key={s} value={s}>
                    {findingLabel(s)}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          {accepting ? (
            <>
              <Field label={t("assessment.triage.owner")}>
                {(fid) => <Input id={fid} required value={owner} onChange={(e) => setOwner(e.target.value)} />}
              </Field>
              <Field label={t("assessment.triage.expires")} hint={t("assessment.triage.expiresHint")}>
                {(fid) => (
                  <Input id={fid} type="datetime-local" required value={expires} onChange={(e) => setExpires(e.target.value)} />
                )}
              </Field>
            </>
          ) : null}
          <div className="md:col-span-2">
            <Field label={t("assessment.triage.justification")}>
              {(fid) => (
                <Textarea id={fid} required rows={3} value={justification} onChange={(e) => setJustification(e.target.value)} />
              )}
            </Field>
          </div>
          <div className="md:col-span-2">
            <ErrorText error={review.error} />
            <Button type="submit" className="mt-2" disabled={review.isPending || !to}>
              {t("assessment.triage.submit")}
            </Button>
          </div>
        </form>
      )}
    </Card>
  );
}

function History({ id }: { id: string }) {
  const history = useQuery({
    queryKey: ["finding", id, "history"],
    queryFn: () => call(api.GET("/v1/findings/{finding_id}/history", { params: { path: { finding_id: id } } })),
  });
  return (
    <Card>
      <CardHeader title={t("assessment.decisions.title")} />
      <ol className="space-y-2 text-sm">
        {history.data?.length === 0 ? <li className="text-zinc-500">{t("assessment.decisions.empty")}</li> : null}
        {history.data?.map((h) => (
          <li key={`${h.at}-${h.to_state}`} className="flex flex-wrap items-center gap-2">
            <span className="text-xs text-zinc-500">{formatDate(h.at)}</span>
            <FindingStateBadge state={h.from_state} /> → <FindingStateBadge state={h.to_state} />
            <span className="text-zinc-400">{h.actor}</span>
            <span className="text-zinc-300">{t("assessment.decisions.quote", { text: h.justification })}</span>
          </li>
        ))}
      </ol>
    </Card>
  );
}
