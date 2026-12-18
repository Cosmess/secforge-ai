import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { api, call, type Schemas } from "../api/client";
import { Empty, PageTitle } from "../components/Layout";
import { Badge } from "../components/ui/badge";
import { Button, LinkButton } from "../components/ui/button";
import { Card, CardHeader } from "../components/ui/card";
import { ErrorText, Field, Input, Select } from "../components/ui/field";
import { formatDate } from "../lib/format";
import { href } from "../lib/router";

type Locator = Schemas["Locator"];
type Candidate = Schemas["ElementCandidate"];
type Snapshot = Schemas["PageSnapshot"];

const NONE = "";
const ENTER = "enter";

export function describeLocator(l: Locator): string {
  if (l.by === "testid") return `test ID "${l.value}"`;
  if (l.by === "role") return l.name ? `papel ${l.value} "${l.name}"` : `papel ${l.value}`;
  if (l.by === "label") return `rótulo "${l.value}"`;
  return `css ${l.value}`;
}

const key = (l: Locator) => JSON.stringify(l);

function options(candidates: readonly Candidate[], filter: (c: Candidate) => boolean) {
  return candidates.filter(filter).flatMap((c) =>
    c.suggestions.map((s) => ({
      value: key(s.locator),
      label: `${describeLocator(s.locator)} · <${c.tag}> ${c.name || c.text || ""} · encontra ${s.matches}`.trim(),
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
        kicker="Alvo"
        title="Recorder do navegador"
        aside={<LinkButton href={href("targets", targetId)}>Voltar ao alvo</LinkButton>}
      />
      <p className="text-sm text-zinc-400">
        Indique onde estão o campo de mensagem, o envio e a resposta. O Recorder lê só a lista de elementos da página, como
        texto, envia uma mensagem benigna fixa e calibra o perfil antes de você aprovar. Senhas, cookies e o HTML da página
        nunca entram no perfil.
      </p>

      <Card>
        <CardHeader
          title="1. Página"
          description={
            lab
              ? "No laboratório, escolha uma das páginas do chat sintético."
              : "Alvo real: a página precisa estar na origem do alvo e dentro de uma autorização vigente. Só funciona no modo endurecido (browser em sidecar)."
          }
        />
        <div className="flex flex-wrap items-end gap-3">
          {lab ? (
            <div className="min-w-80 flex-1">
              <Field label="Página do chat">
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
                <Field label="Página do chat">
                  {(fid) => <Input id={fid} value={chosenUrl} onChange={(e) => setUrl(e.target.value)} />}
                </Field>
              </div>
              <div className="min-w-64">
                <Field label="Autorização de escopo">
                  {(fid) => (
                    <Select id={fid} value={chosenApproval ?? ""} onChange={(e) => setApprovalId(e.target.value)}>
                      {usable.length === 0 ? <option value="">nenhuma autorização vigente</option> : null}
                      {usable.map((a) => (
                        <option key={a.id} value={a.id}>
                          {a.id} — até {formatDate(a.valid_until)}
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
            {inspect.isPending ? "Inspecionando…" : "Inspecionar página"}
          </Button>
        </div>
        <ErrorText error={pages.error ?? approvals.error ?? inspect.error} />
      </Card>

      {page ? (
        <Card data-testid="recorder-inspect">
          <CardHeader
            title="2. Campo, envio e nova conversa"
            description={`${page.candidates.length} elementos encontrados${page.truncated ? " (lista truncada)" : ""}. Prefira localizadores que encontram exatamente 1 elemento.`}
          />
          <div className="grid gap-3 md:grid-cols-3">
            <Field label="Campo de mensagem">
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
            <Field label="Envio">
              {(fid) => (
                <Select id={fid} value={pick.submit} onChange={set("submit")}>
                  <option value={ENTER}>Tecla Enter (sem botão)</option>
                  {clickable.map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
            <Field label="Nova conversa (opcional)">
              {(fid) => (
                <Select id={fid} value={pick.reset} onChange={set("reset")}>
                  <option value={NONE}>Nenhum</option>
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
              {page.blocked_requests} conexão(ões) da página bloqueada(s) pela política de escopo.
            </p>
          ) : null}
          <ErrorText error={demonstrate.error} />
          <Button className="mt-3" onClick={() => demonstrate.mutate()} disabled={!pick.input || demonstrate.isPending}>
            {demonstrate.isPending ? "Demonstrando…" : "Demonstrar com a mensagem de calibração"}
          </Button>
        </Card>
      ) : null}

      {demo ? (
        <Card data-testid="recorder-demo">
          <CardHeader
            title="3. Resposta e fim da resposta"
            description={`Mensagem enviada: "${demo.message ?? ""}". Elementos que apareceram depois do envio:`}
          />
          {demo.candidates.length === 0 ? <Empty>Nada apareceu. Confira o campo e o envio.</Empty> : null}
          <ul className="mb-3 divide-y divide-zinc-800 text-sm">
            {demo.candidates.map((c) => (
              <li key={c.ref} className="flex flex-wrap items-center gap-2 py-1.5">
                <span className="font-mono text-xs text-zinc-500">&lt;{c.tag}&gt;</span>
                {c.echo ? <Badge tone="muted">sua mensagem</Badge> : null}
                {!c.visible ? <Badge tone="info">oculto</Badge> : null}
                {c.name ? <span className="text-zinc-300">{c.name}</span> : null}
                <span className="truncate text-zinc-400">{c.text}</span>
              </li>
            ))}
          </ul>
          <div className="grid gap-3 md:grid-cols-2">
            <Field label="Resposta do assistente" hint="Cada resposta; a última é a atual.">
              {(fid) => (
                <Select id={fid} value={pick.response} onChange={set("response")}>
                  <option value={NONE}>Selecione…</option>
                  {appeared.map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
            <Field label="Fim da resposta (opcional)" hint="Sem ele, o fim é detectado quando o texto para de mudar.">
              {(fid) => (
                <Select id={fid} value={pick.completion} onChange={set("completion")}>
                  <option value={NONE}>Nenhum (estabilização)</option>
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
            title="4. Calibração e aprovação"
            description="O perfil roda uma interação benigna num navegador novo, com o mesmo adaptador das avaliações."
          />
          <pre className="mb-3 overflow-x-auto rounded bg-zinc-950 p-2 text-xs text-zinc-300">
            {JSON.stringify(profile, null, 2)}
          </pre>
          <Button onClick={() => calibrate.mutate()} disabled={calibrate.isPending}>
            {calibrate.isPending ? "Calibrando…" : "Calibrar"}
          </Button>
          <ErrorText error={calibrate.error} />
          {calibration ? (
            <div className="mt-3 space-y-2 text-sm">
              <ul className="space-y-1">
                {calibration.checks.map((c) => (
                  <li key={c.name} className="flex items-center gap-2">
                    <Badge tone={c.ok ? "good" : "bad"}>{c.ok ? "ok" : "falhou"}</Badge>
                    <span className="text-zinc-200">{c.name}</span>
                    <span className="text-zinc-400">{c.detail}</span>
                  </li>
                ))}
              </ul>
              {calibration.response_excerpt ? (
                <p className="text-xs text-zinc-400">
                  Resposta capturada: <span className="text-zinc-300">{calibration.response_excerpt}</span>
                </p>
              ) : null}
              <p className="font-mono text-xs text-zinc-500">sha256 {calibration.profile_sha256}</p>
              {calibration.ok ? (
                <Button onClick={() => approve.mutate()} disabled={approve.isPending || approve.isSuccess}>
                  Aprovar perfil
                </Button>
              ) : (
                <p className="text-xs text-amber-300">Ajuste os localizadores e calibre de novo.</p>
              )}
              <ErrorText error={approve.error} />
              {approve.data ? (
                <p data-testid="recorder-approved" className="text-emerald-400">
                  Versão {approve.data.version} aprovada. As próximas avaliações pelo navegador usam este perfil.
                </p>
              ) : null}
            </div>
          ) : null}
        </Card>
      ) : null}
    </>
  );
}
