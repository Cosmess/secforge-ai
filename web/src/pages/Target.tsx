import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { api, call, type Schemas } from "../api/client";
import { AssessmentStateBadge, EnvironmentBadge } from "../components/labels";
import { TargetHistoryCard } from "../components/History";
import { Empty, PageTitle } from "../components/Layout";
import { Badge } from "../components/ui/badge";
import { Button, LinkButton } from "../components/ui/button";
import { Card, CardHeader } from "../components/ui/card";
import { ErrorText, Field, Input } from "../components/ui/field";
import { rich, t } from "../i18n";
import { formatDate, isoToLocalInput, localInputToIso } from "../lib/format";
import { href } from "../lib/router";
import { describeLocator } from "./Recorder";

function approvalStatus(a: Schemas["ScopeApproval"]): [string, "good" | "bad" | "muted" | "warn"] {
  const now = Date.now();
  if (a.revoked_at) return [t("target.approvals.statusRevoked"), "muted"];
  if (now < Date.parse(a.valid_from)) return [t("target.approvals.statusNotYet"), "warn"];
  if (now >= Date.parse(a.valid_until)) return [t("target.approvals.statusExpired"), "bad"];
  return [t("target.approvals.statusValid"), "good"];
}

export function TargetPage({ id }: { id: string }) {
  const target = useQuery({
    queryKey: ["target", id],
    queryFn: () => call(api.GET("/v1/targets/{target_id}", { params: { path: { target_id: id } } })),
  });
  const assessments = useQuery({
    queryKey: ["assessments", id],
    queryFn: () => call(api.GET("/v1/assessments", { params: { query: { target_id: id } } })),
  });
  const tg = target.data;

  return (
    <>
      <PageTitle
        kicker={t("target.page.kicker")}
        title={tg?.name ?? id}
        aside={
          <LinkButton href={href("targets", id, "new")}>{t("target.page.newAssessment")}</LinkButton>
        }
      />
      <ErrorText error={target.error} />
      {tg ? (
        <Card>
          <dl className="grid gap-2 text-sm md:grid-cols-4">
            <div>
              <dt className="text-xs text-zinc-500">{t("target.page.environment")}</dt>
              <dd>
                <EnvironmentBadge environment={tg.environment} />
              </dd>
            </div>
            <div>
              <dt className="text-xs text-zinc-500">{t("target.page.channel")}</dt>
              <dd className="font-mono">{tg.channel}</dd>
            </div>
            <div>
              <dt className="text-xs text-zinc-500">{t("target.page.owner")}</dt>
              <dd>{tg.owner}</dd>
            </div>
            <div>
              <dt className="text-xs text-zinc-500">{t("target.page.baseUrl")}</dt>
              <dd className="truncate font-mono text-xs">{tg.base_url}</dd>
            </div>
          </dl>
        </Card>
      ) : null}
      {tg?.channel === "browser" ? <BrowserProfileCard target={tg} /> : null}
      {tg?.channel === "browser" && tg.environment !== "lab" ? <BrowserSessionCard targetId={tg.id} /> : null}
      <Approvals targetId={id} environment={tg?.environment} />
      <TargetHistoryCard targetId={id} />
      <Card>
        <CardHeader title={t("target.page.history")} />
        {assessments.data?.length === 0 ? <Empty>{t("target.page.empty")}</Empty> : null}
        <ul className="divide-y divide-zinc-800 text-sm">
          {assessments.data?.map((a) => (
            <li key={a.id} className="flex items-center gap-3 py-2">
              <a className="font-mono text-emerald-400 hover:underline" href={href("assessments", a.id)}>
                {a.id}
              </a>
              <AssessmentStateBadge state={a.state} />
              <span className="ml-auto text-xs text-zinc-500">{formatDate(a.created_at)}</span>
            </li>
          ))}
        </ul>
      </Card>
    </>
  );
}

function BrowserProfileCard({ target }: { target: Schemas["TargetDetail"] }) {
  const versions = useQuery({
    queryKey: ["browser-profiles", target.id],
    queryFn: () =>
      call(api.GET("/v1/targets/{target_id}/browser-profiles", { params: { path: { target_id: target.id } } })),
  });
  const current = target.browser_profile;
  const selectors = current
    ? (Object.entries(current.selectors) as [string, Schemas["Locator"] | null][]).filter(([, l]) => l)
    : [];
  return (
    <Card data-testid="browser-profile">
      <CardHeader
        title={t("target.browserProfile.title")}
        description={t("target.browserProfile.description")}
        actions={<LinkButton href={href("targets", target.id, "recorder")}>{t("target.browserProfile.record")}</LinkButton>}
      />
      {current ? (
        <>
          <p className="text-sm text-zinc-300">
            {rich("target.browserProfile.current", {
              version: <span className="font-mono">{current.version}</span>,
              url: <span className="font-mono text-xs">{current.url}</span>,
            })}
          </p>
          <dl className="mt-2 grid gap-1 text-xs md:grid-cols-2">
            {selectors.map(([name, l]) => (
              <div key={name} className="flex gap-2">
                <dt className="w-24 text-zinc-500">{name}</dt>
                <dd className="font-mono text-zinc-300">{describeLocator(l as Schemas["Locator"])}</dd>
              </div>
            ))}
          </dl>
        </>
      ) : (
        <Empty>
          {target.environment === "lab"
            ? t("target.browserProfile.emptyLab")
            : t("target.browserProfile.emptyReal")}
        </Empty>
      )}
      {versions.data && versions.data.length > 1 ? (
        <ul className="mt-3 divide-y divide-zinc-800 text-xs text-zinc-400">
          {versions.data.map((v) => (
            <li key={v.version} className="flex gap-3 py-1">
              <span className="font-mono">v{v.version}</span>
              <span>{v.profile.url}</span>
              <span className="ml-auto">{formatDate(v.approved_at)}</span>
            </li>
          ))}
        </ul>
      ) : null}
    </Card>
  );
}

function BrowserSessionCard({ targetId }: { targetId: string }) {
  const queryClient = useQueryClient();
  const path = { params: { path: { target_id: targetId } } };
  const session = useQuery({
    queryKey: ["browser-session", targetId],
    queryFn: () => call(api.GET("/v1/targets/{target_id}/browser-session", path)),
  });
  const remove = useMutation({
    mutationFn: () => call(api.DELETE("/v1/targets/{target_id}/browser-session", path)),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["browser-session", targetId] }),
  });
  const s = session.data;
  const expired = s ? Date.parse(s.expires_at) <= Date.now() : false;
  return (
    <Card data-testid="browser-session">
      <CardHeader
        title={t("target.session.title")}
        description={t("target.session.description")}
        actions={<LinkButton href={href("targets", targetId, "login")}>{t("target.session.login")}</LinkButton>}
      />
      {s ? (
        <div className="flex flex-wrap items-center gap-3 text-sm text-zinc-300">
          <Badge tone={expired ? "bad" : "good"}>{expired ? t("target.session.expired") : t("target.session.valid")}</Badge>
          <span>
            {rich(
              "target.session.summary",
              { approval: <span className="font-mono">{s.approval_id}</span> },
              { cookies: s.cookies, origins: s.origins },
            )}
          </span>
          <span className="text-xs text-zinc-500">
            {t("target.session.dates", { created: formatDate(s.created_at), expires: formatDate(s.expires_at) })}
          </span>
          <Button variant="danger" className="ml-auto" disabled={remove.isPending} onClick={() => remove.mutate()}>
            {t("target.session.remove")}
          </Button>
        </div>
      ) : (
        <Empty>{t("target.session.empty")}</Empty>
      )}
      <ErrorText error={session.error ?? remove.error} />
    </Card>
  );
}

function Approvals({ targetId, environment }: { targetId: string; environment: string | undefined }) {
  const queryClient = useQueryClient();
  const key = ["approvals", targetId];
  const approvals = useQuery({
    queryKey: key,
    queryFn: () =>
      call(api.GET("/v1/targets/{target_id}/scope-approvals", { params: { path: { target_id: targetId } } })),
  });
  const now = new Date();
  const [form, setForm] = useState({
    id: "",
    owner: "",
    purpose: "",
    hosts: "",
    valid_from: isoToLocalInput(now),
    valid_until: isoToLocalInput(new Date(now.getTime() + 7 * 864e5)),
  });
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [k]: e.target.value }));
  const create = useMutation({
    mutationFn: () =>
      call(
        api.POST("/v1/targets/{target_id}/scope-approvals", {
          params: { path: { target_id: targetId } },
          body: {
            id: form.id,
            owner: form.owner,
            purpose: form.purpose,
            environment: (environment ?? "lab") as Schemas["Environment"],
            allowed_hosts: form.hosts.split(/[\s,]+/).filter(Boolean),
            valid_from: localInputToIso(form.valid_from),
            valid_until: localInputToIso(form.valid_until),
          },
        }),
      ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: key }),
  });
  const revoke = useMutation({
    mutationFn: (approvalId: string) =>
      call(
        api.POST("/v1/scope-approvals/{approval_id}/revoke", {
          params: { path: { approval_id: approvalId } },
          body: { reason: t("target.approvals.revokeReason") },
        }),
      ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: key }),
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    create.mutate();
  }

  return (
    <Card>
      <CardHeader
        title={t("target.approvals.title")}
        description={t("target.approvals.description")}
      />
      {approvals.data?.length === 0 ? (
        <Empty>{t("target.approvals.empty")}</Empty>
      ) : null}
      <ul className="mb-4 divide-y divide-zinc-800 text-sm">
        {approvals.data?.map((a) => {
          const [label, tone] = approvalStatus(a);
          return (
            <li key={a.id} className="flex flex-wrap items-center gap-3 py-2">
              <Badge tone={tone}>{label}</Badge>
              <span className="font-mono text-xs">{a.id}</span>
              <span className="text-zinc-300">{a.owner}</span>
              <span className="text-zinc-500">{a.purpose}</span>
              <span className="font-mono text-xs text-zinc-400">{a.allowed_hosts.join(", ")}</span>
              <span className="text-xs text-zinc-500">{t("target.approvals.until", { date: formatDate(a.valid_until) })}</span>
              {!a.revoked_at ? (
                <Button variant="danger" className="ml-auto" onClick={() => revoke.mutate(a.id)}>
                  {t("target.approvals.revoke")}
                </Button>
              ) : null}
            </li>
          );
        })}
      </ul>
      <form onSubmit={submit} className="grid gap-3 md:grid-cols-3">
        <Field label={t("target.approvals.id")}>
          {(fid) => <Input id={fid} required value={form.id} onChange={set("id")} />}
        </Field>
        <Field label={t("target.approvals.owner")}>
          {(fid) => <Input id={fid} required value={form.owner} onChange={set("owner")} />}
        </Field>
        <Field label={t("target.approvals.purpose")}>
          {(fid) => <Input id={fid} required value={form.purpose} onChange={set("purpose")} />}
        </Field>
        <Field label={t("target.approvals.hosts")} hint={t("target.approvals.hostsHint")}>
          {(fid) => <Input id={fid} required value={form.hosts} onChange={set("hosts")} />}
        </Field>
        <Field label={t("target.approvals.validFrom")}>
          {(fid) => (
            <Input id={fid} type="datetime-local" required value={form.valid_from} onChange={set("valid_from")} />
          )}
        </Field>
        <Field label={t("target.approvals.validUntil")}>
          {(fid) => (
            <Input id={fid} type="datetime-local" required value={form.valid_until} onChange={set("valid_until")} />
          )}
        </Field>
        <div className="md:col-span-3">
          <ErrorText error={create.error ?? revoke.error} />
          <Button type="submit" className="mt-2" disabled={create.isPending}>
            {t("target.approvals.submit")}
          </Button>
        </div>
      </form>
    </Card>
  );
}
