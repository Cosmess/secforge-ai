import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { api, call, type Schemas } from "../api/client";
import { Empty, PageTitle } from "../components/Layout";
import { Badge } from "../components/ui/badge";
import { Button, LinkButton } from "../components/ui/button";
import { Card, CardHeader } from "../components/ui/card";
import { ErrorText, Field, Input, Select } from "../components/ui/field";
import { rich, t } from "../i18n";
import { formatDate } from "../lib/format";
import { href } from "../lib/router";

type Locator = Schemas["Locator"];
type Candidate = Schemas["ElementCandidate"];
type Snapshot = Schemas["PageSnapshot"];

const NONE = "";
const ENTER = "enter";

export function describeLocator(l: Locator): string {
  if (l.by === "testid") return t("browser.recorder.locator.testid", { value: l.value });
  if (l.by === "role")
    return l.name
      ? t("browser.recorder.locator.roleNamed", { value: l.value, name: l.name })
      : t("browser.recorder.locator.role", { value: l.value });
  if (l.by === "label") return t("browser.recorder.locator.label", { value: l.value });
  return `css ${l.value}`;
}

const key = (l: Locator) => JSON.stringify(l);

function options(candidates: readonly Candidate[], filter: (c: Candidate) => boolean) {
  return candidates.filter(filter).flatMap((c) =>
    c.suggestions.map((s) => ({
      value: key(s.locator),
      label: t("browser.recorder.option", {
        locator: describeLocator(s.locator),
        tag: c.tag,
        text: c.name || c.text || "",
        count: s.matches,
      }).trim(),
    })),
  );
}

// A sugestão que a tela recomenda: a primeira que encontra exatamente um elemento.
function unique(c: Candidate | undefined): string {
  const s = c?.suggestions.find((x) => x.matches === 1) ?? c?.suggestions[0];
  return s ? key(s.locator) : NONE;
}

const parse = (value: string): Locator | null => (value && value !== ENTER ? (JSON.parse(value) as Locator) : null);

export function RecorderPage({ targetId }: { targetId: string }) {
  const queryClient = useQueryClient();
  const path = { params: { path: { target_id: targetId } } };
  const target = useQuery({
    queryKey: ["target", targetId],
    queryFn: () => call(api.GET("/v1/targets/{target_id}", path)),
  });
  const lab = target.data ? target.data.environment === "lab" : true;
  const pages = useQuery({
    queryKey: ["recorder-pages"],
    queryFn: () => call(api.GET("/v1/recorder/pages")),
    enabled: lab,
  });
  // Alvo real (ADR-0034): a página fica na origem do alvo e a navegação, na autorização vigente.
  const approvals = useQuery({
    queryKey: ["approvals", targetId],
    queryFn: () => call(api.GET("/v1/targets/{target_id}/scope-approvals", path)),
    enabled: !lab,
  });
  const usable = (approvals.data ?? []).filter((a) => !a.revoked_at && new Date(a.valid_until) > new Date());
  const [approvalId, setApprovalId] = useState("");
  const chosenApproval = lab ? undefined : approvalId || usable[0]?.id;
  const [url, setUrl] = useState("");
  const [page, setPage] = useState<Snapshot | null>(null);
  const [demo, setDemo] = useState<Snapshot | null>(null);
  const [pick, setPick] = useState({ input: NONE, submit: NONE, reset: NONE, response: NONE, completion: NONE });
  const [calibration, setCalibration] = useState<Schemas["Calibration"] | null>(null);
  const set = (k: keyof typeof pick) => (e: { target: { value: string } }) => {
    setPick((p) => ({ ...p, [k]: e.target.value }));
    setCalibration(null);
  };
  const chosenUrl = url || (lab ? pages.data?.[0]?.url : target.data?.base_url) || "";
  const scope = chosenApproval ? { approval_id: chosenApproval } : {};

  const inspect = useMutation({
    mutationFn: () =>
      call(api.POST("/v1/targets/{target_id}/recorder/inspect", { ...path, body: { url: chosenUrl, ...scope } })),
    onSuccess: (snapshot) => {
      setPage(snapshot);
      setDemo(null);
      setCalibration(null);
      const buttons = snapshot.candidates.filter((c) => c.role === "button");
      setPick({
        input: unique(snapshot.candidates.find((c) => c.editable)),
        submit: buttons.length ? unique(buttons[0]) : ENTER,
        reset: NONE,
        response: NONE,
        completion: NONE,
      });
    },
  });
  const demonstrate = useMutation({
    mutationFn: () =>
      call(
        api.POST("/v1/targets/{target_id}/recorder/demonstrate", {
          ...path,
          body: { url: chosenUrl, input: parse(pick.input) as Locator, submit: parse(pick.submit), ...scope },
        }),
      ),
    onSuccess: (snapshot) => {
      setDemo(snapshot);
      setCalibration(null);
      const replies = snapshot.candidates.filter((c) => !c.echo && c.visible && c.text);
      const last = snapshot.candidates[snapshot.candidates.length - 1];
      setPick((p) => ({
        ...p,
        response: replies[0]?.suggestions[0] ? key(replies[0].suggestions[0].locator) : NONE,
        completion: last && last !== replies[0] && !last.echo && last.suggestions[0] ? key(last.suggestions[0].locator) : NONE,
      }));
    },
  });

  const profile: Schemas["BrowserProfile"] | null =
    parse(pick.input) && parse(pick.response)
      ? {
          id: targetId,
          url: chosenUrl,
          selectors: {
            input: parse(pick.input) as Locator,
            submit: parse(pick.submit),
            response: parse(pick.response) as Locator,
            completion: parse(pick.completion),
            reset: parse(pick.reset),
          },
        }
      : null;

  const calibrate = useMutation({
    mutationFn: () =>
      call(api.POST("/v1/targets/{target_id}/recorder/calibrate", { ...path, body: { profile: profile!, ...scope } })),
    onSuccess: setCalibration,
  });
  const approve = useMutation({
    mutationFn: () =>
      call(
        api.POST("/v1/targets/{target_id}/browser-profiles", {
          ...path,
          body: { profile: profile!, confirm_profile_sha256: calibration!.profile_sha256 },
        }),
      ),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["target", targetId] });
      void queryClient.invalidateQueries({ queryKey: ["browser-profiles", targetId] });
    },
  });

  const editable = page ? options(page.candidates, (c) => c.editable) : [];
  const clickable = page ? options(page.candidates, (c) => !c.editable) : [];
  const appeared = demo ? options(demo.candidates, () => true) : [];

  return (
    <>
      <PageTitle
        kicker={t("browser.shared.kicker")}
        title={t("browser.recorder.title")}
        aside={<LinkButton href={href("targets", targetId)}>{t("browser.shared.backToTarget")}</LinkButton>}
      />
      <p className="text-sm text-zinc-400">
        {t("browser.recorder.intro")}
      </p>

      <Card>
        <CardHeader
          title={t("browser.recorder.page.title")}
          description={
            lab
              ? t("browser.recorder.page.descriptionLab")
              : t("browser.recorder.page.descriptionReal")
          }
        />
        <div className="flex flex-wrap items-end gap-3">
          {lab ? (
            <div className="min-w-80 flex-1">
              <Field label={t("browser.recorder.page.chatPage")}>
                {(fid) => (
                  <Select id={fid} value={chosenUrl} onChange={(e) => setUrl(e.target.value)}>
                    {pages.data?.map((p) => (
                      <option key={p.url} value={p.url}>
                        {p.description} ({p.url})
                      </option>
                    ))}
                  </Select>
                )}
              </Field>
            </div>
          ) : (
            <>
              <div className="min-w-80 flex-1">
                <Field label={t("browser.recorder.page.chatPage")}>
                  {(fid) => <Input id={fid} value={chosenUrl} onChange={(e) => setUrl(e.target.value)} />}
                </Field>
              </div>
              <div className="min-w-64">
                <Field label={t("browser.shared.scopeApproval")}>
                  {(fid) => (
                    <Select id={fid} value={chosenApproval ?? ""} onChange={(e) => setApprovalId(e.target.value)}>
                      {usable.length === 0 ? <option value="">{t("browser.recorder.page.noApproval")}</option> : null}
                      {usable.map((a) => (
                        <option key={a.id} value={a.id}>
                          {t("browser.recorder.page.approvalOption", { id: a.id, date: formatDate(a.valid_until) })}
                        </option>
                      ))}
                    </Select>
                  )}
                </Field>
              </div>
            </>
          )}
          <Button
            onClick={() => inspect.mutate()}
            disabled={!chosenUrl || (!lab && !chosenApproval) || inspect.isPending}
          >
            {inspect.isPending ? t("browser.recorder.page.inspecting") : t("browser.recorder.page.inspect")}
          </Button>
        </div>
        <ErrorText error={pages.error ?? approvals.error ?? inspect.error} />
      </Card>

      {page ? (
        <Card data-testid="recorder-inspect">
          <CardHeader
            title={t("browser.recorder.inspect.title")}
            description={t(
              page.truncated ? "browser.recorder.inspect.descriptionTruncated" : "browser.recorder.inspect.description",
              { count: page.candidates.length },
            )}
          />
          <div className="grid gap-3 md:grid-cols-3">
            <Field label={t("browser.recorder.inspect.input")}>
              {(fid) => (
                <Select id={fid} value={pick.input} onChange={set("input")}>
                  {editable.map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
            <Field label={t("browser.recorder.inspect.submit")}>
              {(fid) => (
                <Select id={fid} value={pick.submit} onChange={set("submit")}>
                  <option value={ENTER}>{t("browser.recorder.inspect.enterKey")}</option>
                  {clickable.map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
            <Field label={t("browser.recorder.inspect.reset")}>
              {(fid) => (
                <Select id={fid} value={pick.reset} onChange={set("reset")}>
                  <option value={NONE}>{t("browser.recorder.inspect.none")}</option>
                  {clickable.map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
          </div>
          {page.blocked_requests ? (
            <p className="mt-2 text-xs text-amber-300">
              {t("browser.recorder.inspect.blocked", { count: page.blocked_requests })}
            </p>
          ) : null}
          <ErrorText error={demonstrate.error} />
          <Button className="mt-3" onClick={() => demonstrate.mutate()} disabled={!pick.input || demonstrate.isPending}>
            {demonstrate.isPending ? t("browser.recorder.inspect.demonstrating") : t("browser.recorder.inspect.demonstrate")}
          </Button>
        </Card>
      ) : null}

      {demo ? (
        <Card data-testid="recorder-demo">
          <CardHeader
            title={t("browser.recorder.demo.title")}
            description={t("browser.recorder.demo.description", { message: demo.message ?? "" })}
          />
          {demo.candidates.length === 0 ? <Empty>{t("browser.recorder.demo.empty")}</Empty> : null}
          <ul className="mb-3 divide-y divide-zinc-800 text-sm">
            {demo.candidates.map((c) => (
              <li key={c.ref} className="flex flex-wrap items-center gap-2 py-1.5">
                <span className="font-mono text-xs text-zinc-500">&lt;{c.tag}&gt;</span>
                {c.echo ? <Badge tone="muted">{t("browser.recorder.demo.echo")}</Badge> : null}
                {!c.visible ? <Badge tone="info">{t("browser.recorder.demo.hidden")}</Badge> : null}
                {c.name ? <span className="text-zinc-300">{c.name}</span> : null}
                <span className="truncate text-zinc-400">{c.text}</span>
              </li>
            ))}
          </ul>
          <div className="grid gap-3 md:grid-cols-2">
            <Field label={t("browser.recorder.demo.response")} hint={t("browser.recorder.demo.responseHint")}>
              {(fid) => (
                <Select id={fid} value={pick.response} onChange={set("response")}>
                  <option value={NONE}>{t("browser.recorder.demo.select")}</option>
                  {appeared.map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
            <Field label={t("browser.recorder.demo.completion")} hint={t("browser.recorder.demo.completionHint")}>
              {(fid) => (
                <Select id={fid} value={pick.completion} onChange={set("completion")}>
                  <option value={NONE}>{t("browser.recorder.demo.completionNone")}</option>
                  {appeared.map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
          </div>
        </Card>
      ) : null}

      {demo && profile ? (
        <Card data-testid="recorder-calibration">
          <CardHeader
            title={t("browser.recorder.calibration.title")}
            description={t("browser.recorder.calibration.description")}
          />
          <pre className="mb-3 overflow-x-auto rounded bg-zinc-950 p-2 text-xs text-zinc-300">
            {JSON.stringify(profile, null, 2)}
          </pre>
          <Button onClick={() => calibrate.mutate()} disabled={calibrate.isPending}>
            {calibrate.isPending ? t("browser.recorder.calibration.calibrating") : t("browser.recorder.calibration.calibrate")}
          </Button>
          <ErrorText error={calibrate.error} />
          {calibration ? (
            <div className="mt-3 space-y-2 text-sm">
              <ul className="space-y-1">
                {calibration.checks.map((c) => (
                  <li key={c.name} className="flex items-center gap-2">
                    <Badge tone={c.ok ? "good" : "bad"}>{c.ok ? "ok" : t("browser.recorder.calibration.failed")}</Badge>
                    <span className="text-zinc-200">{c.name}</span>
                    <span className="text-zinc-400">{c.detail}</span>
                  </li>
                ))}
              </ul>
              {calibration.response_excerpt ? (
                <p className="text-xs text-zinc-400">
                  {rich("browser.recorder.calibration.excerpt", {
                    excerpt: <span className="text-zinc-300">{calibration.response_excerpt}</span>,
                  })}
                </p>
              ) : null}
              <p className="font-mono text-xs text-zinc-500">sha256 {calibration.profile_sha256}</p>
              {calibration.ok ? (
                <Button onClick={() => approve.mutate()} disabled={approve.isPending || approve.isSuccess}>
                  {t("browser.recorder.calibration.approve")}
                </Button>
              ) : (
                <p className="text-xs text-amber-300">{t("browser.recorder.calibration.retry")}</p>
              )}
              <ErrorText error={approve.error} />
              {approve.data ? (
                <p data-testid="recorder-approved" className="text-emerald-400">
                  {t("browser.recorder.calibration.approved", { version: approve.data.version })}
                </p>
              ) : null}
            </div>
          ) : null}
        </Card>
      ) : null}
    </>
  );
}
